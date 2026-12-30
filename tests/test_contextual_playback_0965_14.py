"""Presentation-only contract and actual extracted JS behavior (Node fake DOM).
No test purports to be a physical Android or audio test."""
import ast
import pathlib
import re
import shutil
import subprocess
import unittest

P = pathlib.Path(__file__).resolve().parents[1] / 'app/src/main/python/fredplayer_beta510.py'
H = next(n.value.value for n in ast.parse(P.read_text()).body
         if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
         and n.targets[0].id == 'HTML_NAV')


def part(start, end):
    return H[H.index(start):H.index(end, H.index(start))]


def node_case(test, code, harness=''):
    node = shutil.which('node')
    if not node:
        test.skipTest('Node unavailable')
    result = subprocess.run([node, '-'], input="const assert=require('node:assert/strict');\n"+harness+code,
                            text=True, capture_output=True, timeout=15)
    test.assertEqual(result.returncode, 0, result.stderr)


IDENTITY = (part('function virt14SameTitle(', 'async function virtOpenPortraitAlbum(')
            + part('function virt14Active(', 'async function returnToNowPlaying(')
            + part('function virt14ActivePreviewIndex(', 'function virt14PaintConsultation(')
            + part('function virt14ReceivedIndex(', 'function syncRendererQueueHighlight('))


class ContextualPlaybackTests(unittest.TestCase):
    def test_single_dom_and_passive_metadata(self):
        main = part('<div id="miniplayer"', '<div id="miniPlusPanel"')
        for ident in ('miniplayer','miniSeek','miniPlus','miniart','minipp','miniProgress'):
            self.assertEqual(H.count(f'id="{ident}"'), 1)
        self.assertNotIn('id="miniPlusPortrait"', H)
        self.assertNotIn('id="virt9651PlayPause"', H)
        self.assertNotIn('id="virt9652Seek"', H)
        self.assertNotIn('onclick=', main[:main.index('id="miniSeek"')])
        self.assertNotIn('onclick=', main[main.index('class="minileft"'):main.index('class="minicontrols"')])
        self.assertLess(main.index('id="miniRemaining"'), main.index('id="miniDuration"'))
        self.assertLess(main.index('id="miniDuration"'), main.index('id="miniElapsed"'))
        self.assertLess(main.index('class="minileft"'), main.index('class="minicontrols"'))
        self.assertLess(main.index('class="minicontrols"'), main.index('id="miniPlus"'))
        self.assertLess(main.index('prev()'), main.index('miniPlayPause()'))
        self.assertLess(main.index('miniPlayPause()'), main.index('nextTrack()'))
        self.assertNotIn('stopit()', main)
        self.assertNotIn('seekFromMiniPlayer', main[main.index('class="virt14-main"'):])
        self.assertNotIn('miniBarClick()', main)
        self.assertNotRegex(H, r'\.minileft \.miniart\{display:none!important\}')

    def test_identity_and_modes(self):
        script = r"""
const info={album_id:'a',album:'Album',artist:'Artist',art:'cover',tracks:[
 {title:'First',disc:1,track:1,duration:20},
 {title:'Second',disc:2,track:1,duration:50}
]};
const base={active:true,transport:'PLAYING',album_id:'a',album:'Album',artist:'Artist',index:1,count:2,title:'Second',duration:50,audio_output:'android'};
let albumInfo=info,virtPlayingAlbum=info;
const data={id:'a',tracks:[info.tracks[1],info.tracks[0]],loaded:info};
assert.equal(virt14Direction(base),'local');
for(const audio_engine of ['android','virtuoso']){
 const s={...base,audio_engine};assert(virt14VerifiedPlaying(s,info));
 assert.equal(virt14ActivePreviewIndex(s,data),0); // order differs
}
const outgoing={...base,external_renderer:true,audio_output:'renderer'};
assert.equal(virt14Direction(outgoing),'outgoing');
assert(virt14VerifiedPlaying(outgoing,info));
assert.equal(virt14ActivePreviewIndex(outgoing,data),0);
assert(!virt14VerifiedPlaying({...outgoing,title:'other track'},info));
assert(!virt14VerifiedPlaying({...outgoing,album:'other album'},info));
assert(!virt14VerifiedPlaying({...outgoing,count:3},info));
assert(!virt14VerifiedPlaying({...outgoing,index:null},info));
assert(!virt14VerifiedPlaying({...outgoing,index:'1'},info));
assert(!virt14VerifiedPlaying({...base,transport:'STOPPED'},info));
assert.equal(virt14ActivePreviewIndex({...base,transport:'STOPPED'},data),-1);
assert(virt14Active({...base,transport:'PAUSED_PLAYBACK'}));
assert(!virt14Active({...base,transport:'STOPPED'}));
assert(virt14HasLoaded({...base,active:false,transport:'STOPPED'}));
assert(!virt14HasLoaded({active:false,count:0,transport:'STOPPED'}));
assert.equal(virt14ActivePreviewIndex({...base,album_id:'b'},data),-1);
assert(!virt14VerifiedPlaying({...base,album_id:'__virtuoso_external_renderer__',external_renderer:true},info));
assert.equal(virt14Direction({external_renderer:true,album_id:'__virtuoso_external_renderer__'}),'incoming');
assert.equal(virt14Direction({external_renderer:true,usb_native:true,audio_output:'android'}),'incoming');
assert.equal(virt14Direction({...outgoing,external_renderer:false,external:true}),'outgoing');
assert.equal(virt14Direction({external_renderer:true}),'unknown');
assert(!virt14CatalogAlbum('__mp3f_playlist__'));
const duplicates={...info,tracks:[{...info.tracks[0],title:'Second'},info.tracks[1]]};
assert(!virt14VerifiedPlaying(outgoing,duplicates));
assert.equal(virt14FindTrack(info.tracks[1],duplicates.tracks),1);
assert.equal(virt14FindTrack({title:'Second',disc:9,track:9},duplicates.tracks),-1);
virtPlayingAlbum=null;
assert.equal(virt14ActivePreviewIndex(base,data),0);
assert.equal(virt14ActivePreviewIndex({...base,index:-1},data),-1);
const incoming={...base,external_renderer:true,album_id:'__virtuoso_external_renderer__',audio_output:'android',uri:'track2'};
assert.equal(virt14ReceivedIndex(incoming,{tracks:[{title:'First',uri:'track1'},{title:'Second',uri:'track2'}]}),1);
assert.equal(virt14ReceivedIndex({...incoming,uri:'replaced'},{tracks:[{title:'First',uri:'track1'},{title:'Second',uri:'track2'}]}),-1);
assert.equal(virt14ReceivedIndex(outgoing,{tracks:info.tracks}),-1);
"""
        node_case(self, IDENTITY+script)

    def test_readonly_navigation_and_late_results(self):
        code = (part('function virt14ViewOperation(', 'function virt14SameTitle(')
                + IDENTITY + part('async function returnToNowPlaying(', 'function virt14RenderUnmatched('))
        harness = r"""
let virtViewTail=Promise.resolve(),virtPresentationGeneration=0,virtPlayingAlbum=null,albumInfo=null,albumId=null,view='artists',sideMode='',bottomnav={style:{}};
const info={album_id:'a',album:'Album',artist:'Artist',tracks:[{title:'T',duration:50}]};
let lastState={active:true,transport:'PLAYING',album_id:'a',album:'Album',artist:'Artist',index:0,count:1,title:'T',duration:50,audio_output:'renderer',external_renderer:true};
let calls=[],rendered=0,unmatched=0,queue=0,album=0,resolve,hold=false;
const response=value=>({ok:true,json:async()=>value});
const fetch=async(path,opts)=>{calls.push([path,opts?.method||'GET']);
 if(hold&&path==='/api/show-playing')return new Promise(r=>resolve=()=>r(response({ok:true})));
 return response(path==='/api/album'?info:{ok:true})};
function renderAlbum(){rendered++}
function virt14RenderUnmatched(){unmatched++}
function virt14SyncContext(){}
function toastMsg(){}
async function showRendererQueue(){queue++}
async function virtOpenPortraitAlbum(id,opts){assert.equal(id,'a');assert(opts.scroll);album++}
async function openPlaylist(){throw Error('unexpected playlist')}
"""
        script = r"""
(async()=>{
 await returnToNowPlaying();assert.equal(rendered,1);
 assert.deepEqual(calls,[['/api/show-playing','POST'],['/api/album','GET']]);
 assert.equal(view,'album');
 await virtOpenPlayingAlbum();assert.equal(album,1);
 assert.equal(queue,0);
 calls=[];lastState={...lastState,album_id:'__virtuoso_external_renderer__',audio_output:'android'};
 await returnToNowPlaying();assert.equal(unmatched,1);assert.equal(calls.length,0);
 await virtOpenPlayingAlbum();assert.equal(queue,1);
 calls=[];lastState={...lastState,album_id:'a',audio_output:'renderer',title:'other'};
 await returnToNowPlaying();assert.equal(unmatched,2);assert.equal(rendered,1);
 assert.deepEqual(calls,[['/api/show-playing','POST'],['/api/album','GET']]);
 calls=[];lastState={...lastState,title:'T'};hold=true;const pending=returnToNowPlaying();
 for(let i=0;i<8;i++)await Promise.resolve();
 assert(resolve);virtPresentationGeneration++;view='artists';resolve();await pending;
 assert.equal(rendered,1);assert.equal(view,'artists');assert.deepEqual(calls,[['/api/show-playing','POST']]);
 hold=false;calls=[];lastState={...lastState,transport:'STOPPED',active:false};await returnToNowPlaying();
 assert.equal(calls.length,0);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        node_case(self, code+script, harness)

    def test_context_controls_and_album_technical_data(self):
        code = IDENTITY + part('function virt15LiveView(', 'function virt14ToggleLyrics(') + part('function virt14SetText(', 'function virt14ActivePreviewIndex(')
        harness = r"""
class El{
 constructor(id){this.id=id;this.parentElement=null;this.children=[];this.hidden=false;this.textContent='';this.classList={toggle(){}}}
 appendChild(n){if(n.parentElement)n.parentElement.children=n.parentElement.children.filter(x=>x!==n);n.parentElement=this;this.children.push(n)}
 append(...nodes){nodes.forEach(n=>this.appendChild(n))}
 insertBefore(n,b){this.appendChild(n);this.children.pop();this.children.splice(this.children.indexOf(b),0,n)}
 querySelector(s){return {'.virt14-main':els.main,'.minicontrols':els.group,'.minileft':els.info}[s]}
 setAttribute(k,v){this[k]=v}
}
const ids=['virtPlayerActions','virt14AlbumButton','virt14LyricsButton','playerVisualToggle','castAudioButton','qualityAudioButton','virt14StopButton','virt14AlbumTech','virt14RenduSlot','virt14CastSlot','miniplayer','main','group','info','miniPrev','minipp','miniNext','miniPlus'];
const els=Object.fromEntries(ids.map(id=>[id,new El(id)]));
els.miniplayer.append(els.main);els.main.append(els.info,els.group,els.miniPlus);
els.group.append(els.miniPrev,els.minipp,els.miniNext);
els.virtPlayerActions.append(...ids.slice(1,7).map(id=>els[id]));
const controls=()=>els.group.children.map(x=>x.id);
const document={getElementById:id=>els[id]||null};
const info={album_id:'a',album:'Album',artist:'Artist',tracks:[{title:'First',duration:20}]};
let lastState={active:true,transport:'PLAYING',album_id:'a',album:'Album',artist:'Artist',count:1,index:0,title:'First',duration:20,audio_output:'android'};
let view='album',albumInfo=info,virtPlayingAlbum=info,lyricsAvailable=true,playerVisualMode='cover',sideMode='playlist',remoteLyricsOpen=false;
let virtPortraitAlbumData={loaded:{tracks:[{codec:'FLAC',bits:16,sample_rate:44100,duration:20},{codec:'FLAC',bits:24,sample_rate:96000,duration:30}]}};
const fmtRate=n=>String(n),fmtTime=n=>String(n);
function returnToNowPlaying(){} function virtOpenPlayingAlbum(){}
function visible(){return els.virtPlayerActions.children.filter(x=>!x.hidden).map(x=>x.id)}
"""
        script = r"""
virtPortraitAlbumData.techText=virt14AlbumTechText(virtPortraitAlbumData);
virt14PlaceContextControls();
assert.deepEqual(visible(),['virt14AlbumButton','virt14LyricsButton','playerVisualToggle','qualityAudioButton']);
assert.deepEqual(controls(),['miniPrev','minipp','virt14StopButton','miniNext','miniPlus']);assert(els.info.hidden);
assert.equal(els.virt14StopButton.parentElement,els.group);
assert.equal(els.miniPlus.parentElement,els.group);
const originalStop=els.virt14StopButton,originalPlus=els.miniPlus;
virt14PlaceContextControls();assert.deepEqual(controls(),['miniPrev','minipp','virt14StopButton','miniNext','miniPlus']);
assert.equal(els.virt14AlbumButton.textContent,'Album');
assert(!els.virt14LyricsButton.disabled);
view='album-preview';virt14PlaceContextControls();
assert.deepEqual(visible(),['virt14StopButton']);
assert.deepEqual(controls(),['miniPrev','minipp','miniNext']);assert(!els.info.hidden);
assert.equal(originalStop.parentElement,els.virtPlayerActions);assert.equal(originalPlus.parentElement,els.main);
assert.equal(els.qualityAudioButton.parentElement,els.virt14RenduSlot);
assert.equal(els.castAudioButton.parentElement,els.virt14CastSlot);
assert.match(els.virt14AlbumTech.textContent,/16 bits \/ 24 bits/);
assert.match(els.virt14AlbumTech.textContent,/44100 \/ 96000/);
assert.match(els.virt14AlbumTech.textContent,/50/);
assert.equal(virt14AlbumTechText({loaded:{tracks:[{codec:'FLAC',bits:0,duration:0}]}}),'FLAC');
view='artists';virt14PlaceContextControls();
assert.deepEqual(visible(),['virt14AlbumButton','castAudioButton','qualityAudioButton']);
assert.equal(els.virt14AlbumButton.textContent,'En cours');
lastState={...lastState,active:false,transport:'STOPPED'};virt14SyncContext(lastState);
assert.deepEqual(visible(),['castAudioButton','qualityAudioButton']);
lastState={...lastState,active:true,transport:'PAUSED_PLAYBACK'};virt14SyncContext(lastState);
assert.equal(els.virt14AlbumButton.hidden,false);
for(const v of ['playing-remote','renderer-queue','album']){
 view=v;virt14PlaceContextControls();
 assert.deepEqual(controls(),['miniPrev','minipp','virt14StopButton','miniNext','miniPlus']);
 assert(els.info.hidden);assert.equal(originalStop.parentElement,els.group);assert.equal(originalPlus.parentElement,els.group);
 assert.deepEqual(visible(),['virt14AlbumButton','virt14LyricsButton','playerVisualToggle','qualityAudioButton']);
}
view='artists';virt14PlaceContextControls();assert.deepEqual(controls(),['miniPrev','minipp','miniNext']);assert(!els.info.hidden);
"""
        node_case(self, code+script, harness)

    def test_times_no_art_reload_and_no_idle_invention(self):
        code = (IDENTITY + part('function virt14SetText(', 'function virt14AlbumTechText(')
                + part('function virt14SetArt(', 'function virt14RefreshCurrentView(')
                + part('function virt14PaintMini(', 'let virt14PollIssued'))
        harness = r"""
function el(id){return {id,textContent:'',hidden:false,dataset:{},style:{},classList:{toggle(){}},setAttribute(){},removeAttribute(){},set src(v){this.assigns=(this.assigns||0)+1;this._src=v},get src(){return this._src}}}
const ids=['miniplayer','minititle','minisub','miniart','miniProgress','miniRemaining','miniElapsed','miniDuration','miniPrev','miniNext','minipp'];
const els=Object.fromEntries(ids.map(id=>[id,el(id)]));
const document={getElementById:id=>els[id]||null};
let virtPlayingAlbum=null,albumInfo=null,virt14TitleKey='',cycles=0;
function virt14ScheduleTitle(){cycles++}function fmtTime(n){return String(n)}
function fpIcon(n){return n}
"""
        script = r"""
const s={active:true,transport:'PLAYING',album_id:'a',index:1,count:2,title:'Track',artist:'Artist',art:'/cover',pos:186,duration:308};
virt14PaintMini(s);virt14PaintMini(s);
assert.equal(els.miniRemaining.textContent,'308');assert.equal(els.miniDuration.textContent,'186');assert.equal(els.miniElapsed.textContent,'−122');
assert.equal(els.minisub.textContent,'Artist');assert.equal(els.miniart.assigns,1);assert.equal(cycles,1);assert.equal(els.minipp.disabled,false);
els.miniart.onerror();virt14PaintMini(s);assert(els.miniart.hidden);assert.equal(els.miniart.assigns,1);
virt14PaintMini({...s,pos:187});assert.equal(cycles,1);
virt14PaintMini({...s,duration:0});assert.equal(els.miniRemaining.textContent,'—');assert.equal(els.miniElapsed.textContent,'—');
virt14PaintMini({...s,active:false,transport:'STOPPED'});assert.equal(els.minititle.textContent,'—');assert.equal(els.miniDuration.textContent,'—');assert.equal(els.minipp.disabled,false); // explicit resume of loaded transport
virt14PaintMini(null);assert.equal(els.minipp.disabled,true);
"""
        node_case(self, code+script, harness)

    def test_seek_only_uses_progress_hit_area_and_preserves_restrictions(self):
        code = IDENTITY + part('function seekGaplessActive(', 'function seekSpinnerOn(') + part('async function seekFromMiniPlayer(', 'async function miniPlayPause(')
        harness = r"""
let albumInfo=null,seekBusy=false,calls=[],toasts=[];
let lastState={active:true,transport:'PLAYING',audio_output:'android',duration:100,mode:'normal'};
const document={getElementById:()=>null};
const target={id:'miniSeek',getBoundingClientRect:()=>({left:0,width:100})};
const event={currentTarget:target,clientX:25,clientY:2};
function toastMsg(t){toasts.push(t)}function seekSpinnerOn(){return null}function seekSpinnerOff(){}function update(){}
async function waitSeekResume(){return true}
const fetch=async(path,opts)=>{calls.push([path,JSON.parse(opts.body)]);return {ok:true}};
"""
        script = r"""
(async()=>{
 await seekFromMiniPlayer({...event,currentTarget:{id:'miniplayer'}});assert.equal(calls.length,0);
 await seekFromMiniPlayer(event);assert.deepEqual(calls,[['/api/seek',{seconds:25}]]);
 lastState={...lastState,mode:'gapless'};await seekFromMiniPlayer(event);assert.equal(calls.length,1);
 lastState={...lastState,mode:'normal',audio_engine:'virtuoso'};await seekFromMiniPlayer(event);assert.equal(calls.length,1);
 lastState={...lastState,audio_engine:'android',audio_output:'renderer',external_renderer:true};await seekFromMiniPlayer(event);
 assert.equal(calls.length,2); // existing endpoint decides remote capability
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        node_case(self, code+script, harness)

    def test_preview_see_duration_and_single_scroll(self):
        code = IDENTITY + part('function virt14PaintConsultation(', 'function virt14TrackTechText(')
        harness = r"""
const info={album_id:'a',album:'Album',artist:'Artist',tracks:[{title:'First',duration:20},{title:'Second',duration:30}]};
let albumInfo=info,virtPlayingAlbum=info,view='album-preview';
let virtPortraitAlbumData={id:'a',title:'Album',artist:'Artist',tracks:info.tracks,loaded:info};
const button={hidden:true},list={dataset:{}},frames=[];
const row=i=>({dataset:{virt14Preview:String(i)},attrs:{},see:{},duration:{},isConnected:true,scrolled:0,
 classList:{toggle(){}},setAttribute(name,value){this.attrs[name]=value},getAttribute(name){return this.attrs[name]},
 querySelector(sel){return sel==='.virt14-see'?this.see:this.duration},
 getBoundingClientRect(){return {top:900,bottom:950}},scrollIntoView(){this.scrolled++}});
const rows=[row(0),row(1)];
const content={querySelector:()=>list,querySelectorAll:()=>rows};
const document={getElementById:id=>id==='virt14InProgress'?button:null};
const window={innerHeight:500};
function requestAnimationFrame(cb){frames.push(cb)}
"""
        script = r"""
let s={active:true,transport:'PLAYING',album_id:'a',album:'Album',artist:'Artist',title:'First',index:0,count:2,duration:20,audio_output:'android'};
virt14PaintConsultation(s,true);assert(button.hidden);assert(!rows[0].see.hidden);assert(rows[0].duration.hidden);assert(!rows[1].duration.hidden);
frames.shift()();assert.equal(rows[0].scrolled,1);
virt14PaintConsultation(s);assert.equal(frames.length,0);
s={...s,index:1,title:'Second',duration:30};virt14PaintConsultation(s);
assert(rows[0].see.hidden);assert(!rows[0].duration.hidden);assert(!rows[1].see.hidden);assert(button.hidden);
virt14PaintConsultation(s,true);s={...s,album_id:'b'};virt14PaintConsultation(s);frames.shift()();
assert(!button.hidden);assert(rows.every(r=>r.see.hidden&&!r.duration.hidden));assert.equal(rows[1].scrolled,0);
virt14PaintConsultation({...s,active:false,transport:'STOPPED'});assert(button.hidden);
"""
        node_case(self, code+script, harness)
        self.assertIn('onclick="event.stopPropagation();returnToNowPlaying()">Voir', H)
        self.assertIn('onclick="event.stopPropagation();virtStartPortraitAlbum(', H)

    def test_title_animation_overflow_delay_cancellation(self):
        code = part('let virt14TitleTimer=', "document.addEventListener('visibilitychange'")
        harness = r"""
let calls=[],tasks=new Map(),seq=0;
function setTimeout(cb,ms){tasks.set(++seq,{cb,ms});return seq}
function clearTimeout(i){tasks.delete(i)}
function fire(ms){const entry=[...tasks].find(([k,v])=>v.ms===ms);assert(entry,'timer '+ms);tasks.delete(entry[0]);entry[1].cb()}
const motion={matches:false};
let title={isConnected:true,scrollWidth:50,parentElement:{clientWidth:100},
 animate(frames,opts){const a={frames,opts,cancel(){this.cancelled=true}};calls.push(a);return a}};
const window={matchMedia:()=>motion};
const document={hidden:false,getElementById:()=>title};
"""
        script = r"""
virt14ScheduleTitle();assert.equal(tasks.size,0);
title.scrollWidth=200;virt14ScheduleTitle();assert.equal([...tasks.values()][0].ms,3000);
fire(3000);assert.equal(calls.length,1);assert.equal(calls[0].frames[1].transform,'translateX(-100px)');
calls[0].onfinish();fire(600);assert.equal(calls.length,2);assert(calls[0].cancelled);calls[1].onfinish();
assert.equal([...tasks.values()][0].ms,20000);
virt14CancelTitle();assert.equal(tasks.size,0);assert(calls[1].cancelled);
document.hidden=true;virt14ScheduleTitle();assert.equal(tasks.size,0);
document.hidden=false;motion.matches=true;virt14ScheduleTitle();assert.equal(tasks.size,0);
"""
        node_case(self, code+script, harness)

    def test_consultation_read_only_and_generation(self):
        code = part('function virt14ViewOperation(', 'function virt14RenderConsultation(')
        harness = r"""
let virtViewTail=Promise.resolve(),virtPresentationGeneration=0,view='artists',albumId=null,virtPortraitAlbumData=null,virtPortraitAlbumMode='normal',albumRows=[],artistName='',lastState={};
let calls=[],painted=0,resolve,hold=false,portrait=true;
const info={album_id:'a',album:'Album',artist:'Artist',mode:'gapless',tracks:[{title:'First',duration:20},{title:'Second',duration:30}]};
const response=value=>({ok:true,json:async()=>value});
async function fetch(path,opts){calls.push([path,opts?.method||'GET']);
 if(hold&&path.startsWith('/api/discography-tracks'))return new Promise(r=>resolve=()=>r(response({tracks:[info.tracks[1],info.tracks[0]]})));
 return response(path.startsWith('/api/discography-tracks')?{tracks:[info.tracks[1],info.tracks[0]]}:path==='/api/album'?info:{ok:true})}
const content={innerHTML:''},crumb={},bottomnav={style:{}},document={body:{classList:{toggle(){}}}};
const virtIsPhonePortraitAlbum=()=>portrait;
function navState(){}function setMainViewClass(){}function virt9651ShowHeader(){}function setHeaderBrand(){}function setHeaderAlbum(){}
function virt14RenderConsultation(){painted++}function virt14PaintConsultation(){}
"""
        script = r"""
(async()=>{
 await virtOpenPortraitAlbum('a');
 assert.deepEqual(calls,[['/api/discography-tracks?id=a','GET'],['/api/load-album','POST'],['/api/album','GET']]);
 assert.equal(virtPortraitAlbumMode,'gapless');assert.equal(virtPortraitAlbumData.tracks[0].title,'Second');assert.equal(painted,1);
 calls=[];portrait=false;await virtOpenPortraitAlbum('a');assert.deepEqual(calls,[['/api/load-album','POST'],['/api/album','GET']]);
 assert.equal(virtPortraitAlbumData.tracks[0].title,'First');assert.equal(painted,2);
 calls=[];portrait=true;hold=true;let p=virtOpenPortraitAlbum('a');assert(resolve);++virtPresentationGeneration;view='artists';resolve();await p;
 assert.deepEqual(calls,[['/api/discography-tracks?id=a','GET']]);assert.equal(painted,2);assert.equal(view,'artists');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        node_case(self, code+script, harness)

    def test_declared_grid_geometry_and_protected_transport(self):
        css = part('/* 0.965-15 — compact strip for consultation', '</style>')
        self.assertIn('--virt14-progress:23px;--virt14-main:43px;', css)
        self.assertIn('grid-template-columns:minmax(0,1fr) 132px 44px', css)
        self.assertIn('grid-template-columns:minmax(0,1fr) auto minmax(0,1fr)', css)
        self.assertIn('grid-template-columns:28px 16px minmax(0,1fr) 54px 40px', css)
        self.assertIn('width:54px', css)
        self.assertIn('prefers-reduced-motion:reduce', css)
        self.assertIn('id="virt14StopButton" type="button" onclick="stopit()"', H)
        self.assertNotIn('onclick="purgePlaybackNow()"', part('<div id="miniPlusPanel"', '<dialog id="virtSearchDialog"'))
