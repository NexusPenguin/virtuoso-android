"""One Rendu selector with local authority; DOM wiring is verified separately."""
import pathlib
import re
import shutil
import subprocess
import unittest

P = pathlib.Path(__file__).resolve().parents[1] / 'app/src/main/python/fredplayer_beta510.py'


class RenderSelectorTests(unittest.TestCase):
    def test_static_controls_and_order(self):
        src = P.read_text(encoding='utf-8')
        markup = re.search(r"HTML_NAV\s*=\s*r'''(.*?)'''", src, re.S).group(1)
        for id_ in ('qualityAudioButton', 'castAudioButton', 'miniPlusPanel', 'miniPlus', 'miniSeek'):
            self.assertEqual(markup.count('id="'+id_+'"'), 1, id_)
        panel = markup[markup.index('id="miniPlusPanel"'):markup.index('id="virtSearchDialog"')]
        self.assertLess(panel.index('id="castAudioButton"'), panel.index('id="qualityAudioButton"'))
        self.assertIn('mini-idle', markup)
        self.assertIn('virtSyncLowerPlusAnchors(true)', markup)
        self.assertNotIn('id="miniPlusPortrait"', markup)
        self.assertIn('holder.append(album,lyrics,vu,quality,cast)', markup)
        self.assertIn('group.insertBefore(stop,next)', markup)
        self.assertIn('group.appendChild(plus)', markup)
        self.assertIn('if(r&&quality)r.appendChild(quality);if(c&&cast)c.appendChild(cast)', markup)
        self.assertIn('onclick="openAudioQuality(event)"', markup)

    def test_local_and_remote_authority(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('Node.js unavailable')
        src = P.read_text(encoding='utf-8')
        code = src[src.index('let mp3fQualityPopup=null,'):src.index('let mp3fCastPopup=null')]
        harness = r"""
const assert=require('node:assert/strict');
class El {
 constructor(tag){this.tagName=tag;this.children=[];this.style={};this.dataset={};this.classList={toggle(){}};this.disabled=false;this.parentElement=null;this._text=''}
 appendChild(n){this.children.push(n);n.parentElement=this}
 append(...nodes){nodes.forEach(n=>this.appendChild(n))}
 remove(){if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(x=>x!==this);this.parentElement=null}
 set textContent(s){this._text=s;this.children=[]}
 get textContent(){return this._text+this.children.map(n=>n.textContent).join('')}
 getBoundingClientRect(){return {left:20,top:600,bottom:635}}
}
const q=new El('button'),c=new El('button'),body=new El('body');
const document={getElementById:id=>({qualityAudioButton:q,castAudioButton:c}[id]),createElement:tag=>new El(tag),body,addEventListener(){}};
const window={innerWidth:400,innerHeight:800};
let lastState={external_renderer:true,audio_output:'renderer'},state={ok:true,engine:'virtuoso',audio_output:'android',source_type:'local'};
let calls=[],updates=0;
const fetch=async (path,options)=>{calls.push([path,options]);return {ok:true,json:async()=>options.method==='POST'?{ok:true,engine:JSON.parse(options.body).engine}:state}};
function toastMsg(){} function update(){updates++} function virtPositionLowerPopup(){} function virtRegisterLowerPopup(){} function virtReleaseLowerPopup(){}
"""
        tests = r"""
(async()=>{
 await openAudioQuality({currentTarget:q});
 assert.equal(calls.length,1);
 assert.equal(calls[0][0],'/api/audio-engine');
 assert.equal(mp3fQualityPopup.children.filter(x=>x.tagName==='button').length,2);
 assert.match(mp3fQualityPopup.textContent,/✓  Moteur Virtuoso/);
 closeAudioQuality();assert.equal(calls.length,1);assert.equal(updates,0);
 state={ok:true,engine:'android',audio_output:'renderer',source_type:'local'};
 await openAudioQuality({currentTarget:q});
 assert.equal(mp3fQualityPopup.textContent,'En mode Cast, le rendu est géré par le lecteur de destination.');
 assert.equal(q.disabled,false);assert.equal(q.style.opacity,'.35');
 assert.equal(mp3fQualityPopup.children.length,0);
 closeAudioQuality();assert.equal(calls.length,2);
 state={ok:true,engine:'android',audio_output:'android',source_type:'smb'};
 await openAudioQuality({currentTarget:q});
 assert.equal(mp3fQualityPopup.children.filter(x=>x.tagName==='button')[1].disabled,true);
 closeAudioQuality();
 state={ok:true,engine:'android',audio_output:'android',source_type:'upnp'};
 await openAudioQuality({currentTarget:q});
 const button=mp3fQualityPopup.children.filter(x=>x.tagName==='button')[1];
 await button.onclick();
 assert.equal(calls.filter(x=>x[1].method==='POST').length,1);
 assert.deepEqual(JSON.parse(calls.find(x=>x[1].method==='POST')[1].body),{engine:'virtuoso'});
 assert.equal(updates,1);
 state={ok:true,engine:'android',audio_output:'android',source_type:'local'};
 await openAudioQuality({currentTarget:q});
 const oldButton=mp3fQualityPopup.children.filter(x=>x.tagName==='button')[0];
 state={ok:true,engine:'android',audio_output:'renderer',source_type:'local'};
 await oldButton.onclick();assert.equal(calls.filter(x=>x[1].method==='POST').length,1);
 assert.equal(mp3fQualityPopup.textContent,virtCastRenderMessage);
 closeAudioQuality();
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        r = subprocess.run([node, '-'], input=harness+code+tests, text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
