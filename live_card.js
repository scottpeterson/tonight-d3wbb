// The part of live_card.py that takes the place of the browser. live_card.py puts the functions of LIVE_JS above this
// text, inside one function. Those functions use the names that this file declares: fetch, localStorage, document,
// games, night, render, and the lists of players, which a card file does not have.
const fs=require('fs'),path=require('path');
const REQUEST_MS=10000,TICK_MS=5000,DUE_MS=20*60000,NO_TIP_WAIT_MS=5*60000;
const document={hidden:false};
let night=OPT.day,games=[],base=null,slate=null,written=null,reads=0;
const readAt={};                   // by game id: the values of the last read, and when they first came
function renderNext(){}
function renderNewcomers(){}
function readBox(){}
function gameTotals(){return null;}
function log(t){console.log(new Date().toISOString().slice(0,19).replace('T',' ')+' '+t);}
function save(file,text){const tmp=file+'.tmp';fs.writeFileSync(tmp,text);fs.renameSync(tmp,file);}
function saved(file){try{return fs.readFileSync(file,'utf8');}catch(e){return null;}}

// What the browser remembers across a reload stays in one file, so a restart keeps the finals that a feed showed.
const store=JSON.parse(saved(OPT.state)||'{}');let storeText=JSON.stringify(store);
const localStorage={getItem:k=>k in store?store[k]:null,setItem:(k,v)=>{store[k]=String(v);}};
// The page keeps clockEnds in memory. Here a restart keeps it too.
store.clockEnds=Object.assign(clockEnds,store.clockEnds);
function saveStore(){const t=JSON.stringify(store);if(t!==storeText){save(OPT.state,t);storeText=t;}}

// A request ends after REQUEST_MS, with the whole answer. Node gives a TypeError for a failed connection. It becomes a
// plain Error here, so that a TypeError in the log is a fault of the code or an answer in an unknown form.
async function request(url){
  try{
    const r=await globalThis.fetch(url,{cache:'no-store',headers:{'User-Agent':OPT.agent},signal:AbortSignal.timeout(REQUEST_MS)}),body=await r.arrayBuffer();
    return new Response(body.byteLength?body:null,{status:r.status});
  }catch(e){throw new Error('no answer: '+e.message);}
}
// A path with no host is a file of the built site.
async function siteFile(name){
  if(/^https?:/.test(OPT.source)){const r=await request(OPT.source.replace(/\/*$/,'/')+name+'?t='+Date.now());return {status:r.status,ok:r.ok,value:r.ok?await r.json():null};}
  const t=saved(path.join(OPT.source,name));return {status:t==null?404:200,ok:t!=null,value:t==null?null:JSON.parse(t)};
}
// The Mac's jobs are the only readers of Presto. A game with a Presto feed keeps the scores that those jobs save.
function withoutPresto(slate){
  const isPresto=f=>!!f&&f.type==='presto';
  slate.games.forEach(g=>{
    if(isPresto(g.feed)){g.feed=null;g.presto=true;}
    if(g.alt_feeds)g.alt_feeds=g.alt_feeds.filter(a=>!isPresto(a.feed));
  });
  return slate;
}
async function fetch(url){
  if(/^https?:/.test(url)){reads++;return request(url);}
  const r=await siteFile(url);
  if(r.ok&&url.startsWith('slates/')){
    slate=withoutPresto(r.value);
    // The slate and the card file come from the same build.
    const c=await siteFile('card/'+night+'.json');if(c.ok&&c.value.date===night)base=c.value;
  }
  return {ok:r.ok,status:r.status,json:async()=>r.value};
}

// ---------- the win probability lines
// lines/<night>.json has the line of each game whose feed lists its plays. README.md describes the fields. A fault here
// goes to the log one time, and the live scores go on.
const lineFile=path.join(OPT.out,'lines',night+'.json'),lineFaults=new Set(),lastRead={};   // lastRead: by game id, the read of the present check
let lines={},linesWritten=saved(lineFile);
if(linesWritten)try{lines=JSON.parse(linesWritten);}catch(e){log('the lines of '+night+' are damaged: '+e.message);}
function lineFault(e){if(e instanceof ReferenceError)stop(e);if(!lineFaults.has(e.message)){lineFaults.add(e.message);log('the win probability lines: '+e.message);}}
function addLine(g){
  const st=g.st,s=lastRead[g.id];
  // check() did not accept a read whose score or state the game does not have.
  if(!s||!modeled(g)||!(s.complete?st.final:st.live)||!st.score||st.score[0]!==s.home||st.score[1]!==s.away)return;
  if(!(s.plays||[]).length){
    // A read with no plays has no new line. A line with another score is older than the card.
    if(lines[g.id]&&String(lines[g.id].score)!==String(st.score))delete lines[g.id];
    return;
  }
  const n=s.regulation,parts=Math.max(n,s.period),end=wpElapsed(parts,0,n),starts=[];
  for(let p=1;p<=parts;p++)starts.push(p===1?0:wpElapsed(p-1,0,n));
  // The last point of wpPoints is the present state. A stat crew can correct the clock, so a play can be after it.
  const points=wpPoints(g,s),[at,chance]=points.pop(),now=s.complete?end:at;
  const all=points.filter(p=>p[0]<=now).sort((a,b)=>a[0]-b[0]).concat([[now,chance]]).map(([t,c])=>[t,Math.round(c*1000)/1000]);
  if(all.length>1)lines[g.id]={part:n===2?'half':'quarter',regulation:n,starts,end,points:all,score:[s.home,s.away],complete:s.complete};
}
function saveLines(){
  const text=JSON.stringify(lines)+'\n';
  if(text===linesWritten||(linesWritten==null&&!Object.keys(lines).length))return;
  fs.mkdirSync(path.dirname(lineFile),{recursive:true});save(lineFile,text);linesWritten=text;
}

// ---------- the card file
// The three interest scores of a card, as card_values() in build_site.py works them out.
function interests(g,st,c){
  const by=k=>{const h=c.home.ranks[k],a=c.away.ranks[k];return h||a?interest(Object.assign({},g,{home_rank:h,away_rank:a}),st):null;};
  return {rating:interest(g,st),poll:by('poll'),npi:by('npi')};
}
// The period and the clock as text, from the page's status text: "2:30 OT2" gives "2nd overtime" and "2:30". A saved score
// has a status such as "04:55 Q4". A status in another form is the period, and the clock is null.
const ordinal=n=>n+(['th','st','nd','rd'][n]||'th');
function periodText(status){
  const m=/^(?:(\d+:\d+)|(End))\s+(?:Q(\d+)|OT(\d*)|(\d\w\w half))$/.exec(status);
  if(!m)return {period:status,clock:null};
  const name=m[3]?ordinal(+m[3])+' quarter':m[5]||(m[4]?ordinal(+m[4])+' overtime':'Overtime');
  return m[2]?{period:'End of '+name,clock:null}:{period:name,clock:m[1].replace(/^0(?=\d:)/,'')};
}
// The live values of a game in progress, or null. A game that ended with no confirmed final has `over` and the period "Final pending".
function liveOf(g,st,c,now){
  if(st.final||g.off||!st.score||!(st.live||st.ended||snapLive(st,now)))return null;
  const text=periodText(st.ended?'Final pending':atHalf(st)?'Halftime':st.live?st.status:st.snap.status);
  // The chance of the page. A saved score with no readable clock would get the chance of an older score, so it gets null.
  const homeChance=modeled(g)&&(!st.snap||periodText(st.snap.status).clock!==null)?st.wp:null;
  const v={score:st.score,period:text.period,clock:text.clock,over:!!st.ended,interest:interests(g,st,c),homeChance};
  const key=JSON.stringify(v),last=readAt[g.id];
  if(!last||last.key!==key)readAt[g.id]={key,at:new Date(!st.live&&st.snap?st.snap.at:now).toISOString()};
  return {score:v.score,period:v.period,clock:v.clock,over:v.over,updated:readAt[g.id].at,interest:v.interest,homeChance};
}
// Each game has a status: scheduled, live, or final. A postponed or canceled game is scheduled, and `off` has the word.
function cardOf(c,g,now){
  if(!g||c.final)return Object.assign({},c,{status:cardStatus(c.final,null)});
  const st=g.st,live=liveOf(g,st,c,now),out=Object.assign({},c,{status:cardStatus(st.final,live),off:g.off||null,stats:g.link||c.stats||null,statsLabel:g.presto?c.statsLabel:statsLabel(g,st)});
  // A scheduled game keeps the label of its card. statsLabel() knows only the women's Presto addresses.
  if(out.status==='scheduled'&&!g.presto)out.statsLabel=statsLabel(g,st)||c.statsLabel;
  if(st.final)return Object.assign(out,{final:st.score,winnerChance:winnerChance(g,st),interest:interests(g,st,c),upset:isUpset(g,st)});
  return live?Object.assign(out,{live}):out;
}
function render(){
  const now=Date.now(),byId=new Map(games.map(g=>[g.id,g]));
  const text=JSON.stringify(Object.assign({},base,{games:base.games.map(c=>cardOf(c,byId.get(c.id),now))}))+'\n';
  saveStore();
  // The lines come first, so a reader that sees a new score finds a line that is at least as new.
  try{saveLines();}catch(e){lineFault(e);}
  if(text===written)return;
  save(path.join(OPT.out,night+'.json'),text);written=text;
  log('wrote '+night+'.json: '+games.filter(g=>g.st.live||snapLive(g.st,now)).length+' live, '+games.filter(g=>g.st.final).length+' final, '+reads+' feed reads');
}

// ---------- the run
function stop(e){log('stopped: '+e.stack);process.exit(1);}
// After a final from the clock (clockFinal() of the page), the program reads the game for CLOCK_WATCH_MS more. If the game
// goes on or the score changes, it is live again.
const CLOCK_WATCH_MS=15*60000;
function watched(g,now){const end=clockEnds[g.id];return !!end&&!g.final&&now<end.at+CLOCK_FINAL_MS+CLOCK_WATCH_MS;}
function forgetFinal(g){const all=remembered();delete all[g.id];localStorage.setItem(KEY+'-finals',JSON.stringify(all));g.st.final=false;g.st.finalRead=false;}
function afterFinal(g,s,now){
  const end=clockEnds[g.id];
  if(!g.st.final||!end)return s;
  // A feed in an earlier period than the final shows the host's next game.
  if(s.period<end.period)return null;
  if(s.complete&&!s.byClock){delete clockEnds[g.id];return s;}
  if(s.byClock&&end.home===s.home&&end.away===s.away)return s;
  forgetFinal(g);log(g.id+': the game goes on after a final from the clock');
  return clockFinal(g,s,now);
}
// Each read asks for the full feed, which lists the plays. After a final, the page asks for the small one.
// check() ignores each error of a read, as the page does. A ReferenceError is always a fault of the code, so it stops the
// program. A TypeError can come from one school's feed in an unknown form. The log has it, and the other games continue.
const pageRead=readFeed,logged=new Set();
readFeed=async function(g,full){
  try{const s=await pageRead(g,true);return lastRead[g.id]=s&&afterFinal(g,s,Date.now());}catch(e){
    if(e instanceof ReferenceError)stop(e);
    if(e instanceof TypeError&&!logged.has(g.id)){logged.add(g.id);log(g.id+': '+e.stack);}
    throw e;
  }
};
// The page adds no game to an open board. A game that the slate gets during the night comes in here.
// A slate on this Mac costs nothing to read, and another program can write new scores into it each minute.
const LOCAL=!/^https?:/.test(OPT.source),LOCAL_SLATE_MS=60000;
// Such a slate takes the feed away from a game that has a saved score, when the feed never showed the game. Without this,
// a feed of the host's other game turns the saved score into "Final pending" (feedMovedOn()).
function dropFeeds(){
  const now=new Map(slate.games.map(g=>[g.id,g]));
  games.forEach(g=>{
    const x=now.get(g.id);if(!x||x.feed||!g.feed||g.st.seen||g.st.final)return;
    Object.assign(g,{feed:null,alt_feeds:[]});Object.assign(g.st,{other:false,ended:false,nextAt:null});
  });
}
const pageRefresh=refreshSlate;
refreshSlate=async function(){
  const tips=new Map(games.map(g=>[g.id,g.tip]));
  await pageRefresh();
  if(LOCAL&&slate.date===night)dropFeeds();
  // The slate can correct a time. The game's next read was set from the old time.
  games.forEach(g=>{if(g.tip!==tips.get(g.id)&&!g.st.live&&!g.st.final){g.st.noStats=false;g.st.nextAt=firstCheck(g,Date.now());}});
  const known=new Set(games.map(g=>g.id)),added=slate.date===night?slate.games.filter(g=>!known.has(g.id)):[];
  if(!added.length)return;
  added.forEach(g=>{g.st=initState(g);g.st.nextAt=firstCheck(g,Date.now());});
  games=games.concat(added);render();
};
// The page calls check() again for a game whose read did not end yet, because it sets the time of the next check only
// after the read. Here a game has one read at a time. Each result is written at once, so a slow feed delays only its game.
const pageCheck=check,busy=new Set();
check=async function(g){
  if(busy.has(g.id))return;
  busy.add(g.id);
  const st=g.st,status=st.final?st.status:null;
  delete lastRead[g.id];
  try{await pageCheck(g);try{addLine(g);}catch(e){lineFault(e);}}catch(e){if(e instanceof ReferenceError)stop(e);log(g.id+': '+e.message);g.st.nextAt=Date.now()+RETRY_MS;}finally{busy.delete(g.id);}
  // A read with no answer or of another game changes nothing in a final.
  if(status&&st.final&&(st.ended||st.noStats))Object.assign(st,{ended:false,noStats:false,status});
  render();
};
// The interest score of a game sets the time of its next read, as on the page. A game with no time can start at any moment,
// so before its first score it is read after NO_TIP_WAIT_MS at the latest.
const pageNext=nextCheck;
nextCheck=function(g,st,now){
  if(st.final)return watched(g,now)?now+CLOCK_FINAL_MS:null;
  const at=pageNext(g,st,now);
  return at&&!st.seen&&!tipMs(g)?Math.min(at,now+NO_TIP_WAIT_MS):at;
};
// With more games on than BUDGET_PER_MIN reads can serve, the game that is due the longest comes first. By interest, the
// games at the end of the list got no read for up to 57 minutes (the 144 games of 2026-12-05, simulated).
dueOrder=function(a,b){return (a.st.seen?1:0)-(b.st.seen?1:0)||a.st.nextAt-b.st.nextAt;};
// No read of a game can count after LAST_LOOK_MS. A game with no time can start until the night ends, at 09:00 UTC.
function canBeLive(g,now){
  if(g.st.final)return watched(g,now);
  if(g.off)return false;
  const tip=tipMs(g);return now<(tip?tip+LAST_LOOK_MS:Date.parse(prevDay(g.date)+'T09:00:00Z')+2*86400000);
}
// A game with no time is not due. When a program runs for another game, it reads that game too.
function isDue(g,now){const tip=tipMs(g);return !!tip&&now>=tip-DUE_MS&&canBeLive(g,now);}
function finish(){
  // A score that no read can change any more is not live.
  games.forEach(g=>{const st=g.st;if(!st.final&&(st.live||snapLive(st))){st.live=false;st.ended=true;}});
  // With no file, the next start tries again.
  try{render();}catch(e){stop(e);}
  log('done: no game of '+night+' can be live, '+reads+' feed reads');process.exit(0);
}
async function step(){
  if(!games.some(g=>canBeLive(g,Date.now()))){finish();return;}
  if(LOCAL&&Date.now()-slateAt>=LOCAL_SLATE_MS)await refreshSlate();
  await tick();render();
}
(async function(){
  let r;try{r=await fetch('slates/'+night+'.json');}catch(e){r={ok:false,status:e.message};}
  if(r.status===404){if(!OPT.ifDue)log('no games on '+night);return;}
  if(!r.ok){log('the slate of '+night+' did not load: '+r.status);process.exitCode=OPT.tryLater;return;}
  if(!base){log('there is no card file of '+night);process.exitCode=1;return;}
  games=(await r.json()).games.map(g=>Object.assign(g,{st:initState(g)}));
  if(OPT.ifDue&&!games.some(g=>isDue(g,Date.now())))return;
  written=saved(path.join(OPT.out,night+'.json'));
  Object.keys(clockEnds).forEach(id=>{if(id.slice(0,10)<prevDay(night))delete clockEnds[id];});
  games.forEach(g=>{const now=Date.now();g.st.nextAt=g.st.final?nextCheck(g,g.st,now):firstCheck(g,now);});
  render();
  const next=()=>step().catch(e=>{if(e instanceof ReferenceError)stop(e);log(e.message);});
  next();setInterval(next,TICK_MS);
})();
