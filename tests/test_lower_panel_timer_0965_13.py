"""Fake clock and DOM: exclusive contextual rows and owner-scoped popup lifetime."""
import pathlib
import shutil
import subprocess
import unittest

P = pathlib.Path(__file__).resolve().parents[1] / 'app/src/main/python/fredplayer_beta510.py'


class LowerPanelTimerTests(unittest.TestCase):
    def test_two_independent_timers(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('Node.js unavailable')
        src = P.read_text(encoding='utf-8')
        code = src[src.index('// 0.965-13 — independent contextual rows'):src.index('function virtPositionLowerPopup(')]
        code += src[src.index('function virtSyncLowerPlusAnchors('):src.index('function fpIcon(')]
        code += src[src.index('function virtToggleUnifiedPlus('):src.index("let virtPlusAudioEngine")]
        code += src[src.index('function virtDiscographySetTop('):src.index('function virtDiscographyResetIdle(')]
        harness = r"""
const assert=require('node:assert/strict');
let clock=0,next=1,timers=new Map(),history=[];
const setTimeout=(fn,ms)=>{const id=next++;timers.set(id,{fn,at:clock+ms});history.push(fn);return id};
const clearTimeout=id=>timers.delete(id);
function tick(ms){const end=clock+ms;while(true){
 const t=[...timers].sort((a,b)=>a[1].at-b[1].at)[0];
 if(!t||t[1].at>end)break;
 clock=t[1].at;timers.delete(t[0]);t[1].fn();
}clock=end}
const classes=new Set(['fp-album-view']);
const cl={contains:x=>classes.has(x),add:(...args)=>args.forEach(x=>classes.add(x)),remove:(...args)=>args.forEach(x=>classes.delete(x))};
function el(id){return {id,hidden:true,isConnected:true,attrs:{},glyphs:{},querySelector(sel){return this.glyphs[sel]??=( {textContent:''} )},setAttribute(k,v){this.attrs[k]=v},getAttribute(k){return this.attrs[k]},closest(sel){return sel.includes('#miniPlusPanel')?this:null},remove(){this.isConnected=false}}}
const lower=el('miniPlusPanel'),upper=el('virtUnifiedExtraRow'),main=el('miniPlus'),portrait=el('miniPlusPortrait'),up=el('upperPlus'),aspect=el('aspect');
const els={miniPlus:main,miniPlusPortrait:portrait,miniPlusPanel:lower,virtUnifiedExtraRow:upper,virtDiscographyAspectMenu:aspect};
const listeners={},windowListeners={};
const docListen=(name,fn)=>(listeners[name]??=[]).push(fn);
const document={hidden:false,body:{classList:cl},getElementById:id=>els[id]||null,querySelector:()=>up,addEventListener:docListen};
const window={matchMedia:()=>({matches:false}),addEventListener:(name,fn)=>(windowListeners[name]??=[]).push(fn)};
function emit(name,e={}){for(const fn of listeners[name]||[])fn(e)}
function emitWindow(name,e={}){for(const fn of windowListeners[name]||[])fn(e)}
let view='album',virt9651Central='cover',virtVisualOpen=false,virtDiscographyAspectOpen=false,virtDiscographyIdle=null;
let mp3fQualityPopup=null,mp3fCastPopup=null,reads=0,cleaned=0;
function virtSyncVisualPanels(){cleaned++}
function closeAudioQuality(){let p=mp3fQualityPopup;mp3fQualityPopup=null;p.remove();virtReleaseLowerPopup(p)}
function closeCastDestinations(rearm=true){let p=mp3fCastPopup;mp3fCastPopup=null;p.remove();virtReleaseLowerPopup(p,rearm)}
function virtSyncLowerPanelGeometry(){}
const virtReadAudioEngine=async()=>{reads++};
const virtUpdateStats=async()=>{},virtRefreshPlusEngine=async()=>{};
const own=()=>el('popup'),event={target:lower,pointerId:6};
function openLower(){virtToggleMiniPlus({currentTarget:main});assert.equal(lower.hidden,false);assert.equal(upper.hidden,true)}
function openUpper(){virtToggleUnifiedPlus();assert.equal(upper.hidden,false);assert.equal(lower.hidden,true)}
"""
        tests = r"""
openLower();assert.equal(timers.size,1);tick(7999);assert.equal(lower.hidden,false);tick(1);assert.equal(lower.hidden,true);assert.equal(timers.size,0);
openLower();tick(6500);emit('click',event);tick(7999);assert.equal(lower.hidden,false);tick(1);assert.equal(lower.hidden,true);
openLower();const obsolete=history.at(-1);virtToggleMiniPlus();openLower();obsolete();assert.equal(lower.hidden,false);assert.equal(timers.size,1);
emit('pointerdown',event);assert.equal(timers.size,0);tick(20000);emit('pointercancel',event);assert.equal(timers.size,1);tick(8000);assert(lower.hidden);
openLower();tick(6000);mp3fQualityPopup=own();virtRegisterLowerPopup(mp3fQualityPopup,lower);assert.equal(timers.size,0);tick(20000);assert(!lower.hidden);
closeAudioQuality();tick(7999);assert(!lower.hidden);tick(1);assert(lower.hidden);
openLower();mp3fQualityPopup=own();const unrelated=el('album');unrelated.closest=()=>null;virtRegisterLowerPopup(mp3fQualityPopup,unrelated);tick(8000);assert(lower.hidden);assert(mp3fQualityPopup!==null);closeAudioQuality();
openLower();mp3fCastPopup=own();virtRegisterLowerPopup(mp3fCastPopup,lower);
const stale=history.at(-1);openUpper();assert.equal(mp3fCastPopup,null);assert.strictEqual(timers.size,1);stale();assert(!upper.hidden);tick(7999);assert(!upper.hidden);tick(1);assert(upper.hidden);
openUpper();const oldUpper=history.at(-1);virtVisualOpen=true;virtDiscographyAspectOpen=true;aspect.hidden=false;
openLower();assert.equal(virtVisualOpen,false);assert(aspect.hidden);assert.equal(up.getAttribute('aria-expanded'),'false');oldUpper();assert(!lower.hidden);assert.equal(timers.size,1);
mp3fQualityPopup=own();virtRegisterLowerPopup(mp3fQualityPopup,lower);virtDiscographySetTop(true);assert(lower.hidden&&!upper.hidden);assert.equal(mp3fQualityPopup,null);
virtContextClose();openLower();mp3fCastPopup=own();virtRegisterLowerPopup(mp3fCastPopup,lower);
virtToggleMiniPlus();assert(lower.hidden);assert.equal(mp3fCastPopup,null);assert.equal(timers.size,0);
openLower();document.hidden=true;emit('visibilitychange');tick(25000);assert(!lower.hidden);assert.equal(timers.size,0);
document.hidden=false;emit('visibilitychange');tick(7999);assert(!lower.hidden);tick(1);assert(lower.hidden);
openLower();emitWindow('pagehide');tick(20000);assert(!lower.hidden);emitWindow('pageshow');tick(8000);assert(lower.hidden);
openLower();tick(4000);emitWindow('resize');tick(7999);assert(!lower.hidden);tick(1);assert(lower.hidden);
openLower();main.isConnected=false;virtLowerReconcile();assert(lower.hidden);assert.equal(timers.size,0);main.isConnected=true;
openLower();view='artists';virtLowerReconcile();assert(lower.hidden);view='album';
classes.add('virt9651-phone');virt9651Central='disco';virtDiscographySetTop(true);assert.equal(timers.size,0);tick(20000);assert(!upper.hidden);
virtToggleMiniPlus({currentTarget:main});assert(upper.hidden&&!lower.hidden);assert.equal(timers.size,1);assert.equal(main.getAttribute('aria-expanded'),'true');
assert.equal(main.querySelector('.virt14-plus-symbol').textContent,'−');
main.isConnected=false;virtLowerReconcile();assert(lower.hidden);assert.equal(timers.size,0);main.isConnected=true;assert.equal(main.querySelector('.virt14-plus-symbol').textContent,'+');
classes.delete('virt9651-phone');classes.delete('fp-album-view');classes.add('fp-library-navigation');view='artists';virt9651Central='cover';
openLower();assert.equal(timers.size,1);tick(8000);assert(lower.hidden);
openUpper();assert.equal(timers.size,0); // historic desktop-library exception
virtContextClose();assert(timers.size===0);
"""
        r = subprocess.run([node, '-'], input=harness+code+tests, text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_popup_wiring_and_no_poll_reset(self):
        src = P.read_text(encoding='utf-8')
        self.assertIn('virtRegisterLowerPopup(popup,anchor)', src)
        self.assertIn('virtReleaseLowerPopup(popup,rearm)', src)
        self.assertIn('closeCastDestinations(false);void openCastDestinations({currentTarget:anchor})', src)
        self.assertIn('if(mp3fCastPopup!==popup)return;', src)
        self.assertIn('mp3fCastDiscovery.controller.abort()', src)
        main = src[src.index("HTML_NAV=r'''"):]
        update = main[main.index('async function update(){'):main.index('setInterval(update,500)')]
        self.assertNotIn('virtLowerReset(', update)
        self.assertNotIn('virtContextReset(', update)

    def test_cast_refresh_does_not_reopen_closed_window(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('Node.js unavailable')
        src = P.read_text(encoding='utf-8')
        code = src[src.index('let mp3fCastPopup=null,'):src.index('function closeTrackDetails()')]
        harness = r"""
const assert=require('node:assert/strict');
class El {
 constructor(tag){this.tagName=tag;this.children=[];this.style={};this.parentElement=null;this.isConnected=true;this.disabled=false}
 appendChild(n){this.children.push(n);n.parentElement=this}
 remove(){this.isConnected=false;if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(x=>x!==this);this.parentElement=null}
 set innerHTML(s){this.children=[]}
 getBoundingClientRect(){return {left:20,top:600,bottom:635}}
}
const anchor=new El('button'), body=new El('body');
const document={body,createElement:t=>new El(t),querySelector:()=>anchor,addEventListener(){}};
const window={innerWidth:400,innerHeight:800};
let virtLocalEngine={engine:'android'},lastState={},owners=new Set(),calls=[],resolveScan,holdDiscovery=false,resetCount=0;
function virtRegisterLowerPopup(p,a){assert.equal(a,anchor);owners.add(p)}
function virtReleaseLowerPopup(p,rearm){owners.delete(p);if(rearm)resetCount++}
function virtPositionLowerPopup(){} function toastMsg(){} function syncMpf3Volume(){} async function virtReadAudioEngine(){} function virtLowerReset(){resetCount++}
const fetch=async (path,opts)=>{
 calls.push([path,opts.method]);
 if(path==='/api/upnp-scan')return new Promise(r=>resolveScan=()=>r({ok:true}));
 if(holdDiscovery)return new Promise((resolve,reject)=>opts.signal.addEventListener('abort',()=>reject(Error('aborted')),{once:true}));
 return {ok:true,json:async()=>({audio_output:'android',renderers:[]})};
};
"""
        tests = r"""
(async()=>{
 await openCastDestinations({currentTarget:anchor});
 assert.equal(owners.size,1);
 let refresh=mp3fCastPopup.children.find(x=>x.textContent==='Actualiser les appareils');
 const pending=refresh.onclick();closeCastDestinations();
 assert.equal(owners.size,0);resolveScan();await pending;
 assert.equal(mp3fCastPopup,null);
 assert.equal(calls.filter(x=>x[0]==='/api/upnp-devices').length,1);
 await openCastDestinations({currentTarget:anchor});
 refresh=mp3fCastPopup.children.find(x=>x.textContent==='Actualiser les appareils');
 const old=mp3fCastPopup,refreshPending=refresh.onclick();
 const before=resetCount;resolveScan();await refreshPending;await Promise.resolve();
 assert.notEqual(mp3fCastPopup,old);assert.equal(owners.size,1);assert.equal(resetCount,before);
 closeCastDestinations();assert.equal(owners.size,0);
 holdDiscovery=true;
 const discovery=openCastDestinations({currentTarget:anchor});
 const controller=mp3fCastDiscovery.controller;closeCastDestinations();
 assert(controller.signal.aborted);assert.equal(mp3fCastDiscovery,null);
 await discovery;assert.equal(mp3fCastPopup,null);assert.equal(owners.size,0);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        r = subprocess.run([node, '-'], input=harness+code+tests, text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
