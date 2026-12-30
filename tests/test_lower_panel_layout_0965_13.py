"""Static layout invariants + geometry simulation. Real viewport tests require a browser."""
import pathlib
import shutil
import subprocess
import unittest

P = pathlib.Path(__file__).resolve().parents[1] / 'app/src/main/python/fredplayer_beta510.py'


class LowerPanelLayoutTests(unittest.TestCase):
    def test_scoped_position_and_responsive_rules(self):
        src = P.read_text(encoding='utf-8')
        css = src[src.index('/* 0.965-15 — compact strip for consultation'):src.index('</style>', src.index('/* 0.965-15 — compact strip for consultation'))]
        self.assertIn('--virt-lower-offset:0px', css)
        self.assertIn('.virt-mini-plus-open{--virt-lower-offset:var(--virt-lower-height)}', css)
        self.assertIn('bottom:calc(var(--virt-lower-offset) + var(--virt-bottom-safe))', css)
        self.assertIn('#miniPlusPanel{\n bottom:var(--virt-bottom-safe)', css)
        self.assertIn('min-height:48px', css)
        self.assertIn('--virt14-progress:23px;--virt14-main:43px', css)
        self.assertIn('grid-template-columns:minmax(0,1fr) 132px 44px', css)
        self.assertIn('flex-wrap:wrap', css)
        self.assertIn('overflow-x:hidden', css)
        self.assertIn('prefers-reduced-motion:reduce', css)
        self.assertNotIn('virt9651-phone #miniplayer{display:none!important}', src)
        self.assertIn('var(--virt14-bar-height) - var(--virt-lower-offset)', css)
        self.assertIn('grid-template-columns:minmax(0,1fr) auto minmax(0,1fr)', css)

    def test_measurement_and_popup_position(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('Node.js unavailable')
        src = P.read_text(encoding='utf-8')
        code = src[src.index('function virtPositionLowerPopup('):src.index("document.addEventListener('DOMContentLoaded',()=>{\n const panel=document.getElementById('miniPlusPanel');")]
        harness = r"""
const assert=require('node:assert/strict');
let height=72,open=true,portrait=false,offset='',writes=0,scroll=0;
const panel={hidden:false,getBoundingClientRect:()=>({height})};
const body={classList:{contains:x=>x==='virt-mini-plus-open'?open:portrait},style:{getPropertyValue:()=>offset,setProperty:(key,val)=>{assert.equal(key,'--virt-lower-height');offset=val;writes++}}};
const progress={getBoundingClientRect:()=>({bottom:750})};
const wrap={getBoundingClientRect:()=>({bottom:690}),get scrollTop(){return scroll},set scrollTop(x){scroll=x}};
const document={body,getElementById:id=>id==='miniPlusPanel'?panel:progress,querySelector:()=>wrap};
const window={innerWidth:320};
const anchor={isConnected:true,closest:()=>panel,getBoundingClientRect:()=>({left:240,top:630})};
const popup={parentElement:body,style:{},getBoundingClientRect:()=>({width:280,height:200})};
"""
        tests = r"""
virtSyncLowerPanelGeometry();assert.equal(offset,'72px');assert.equal(writes,1);
virtSyncLowerPanelGeometry();assert.equal(writes,1);
height=115;virtSyncLowerPanelGeometry();assert.equal(offset,'115px');
panel.hidden=true;height=0;virtSyncLowerPanelGeometry();assert.equal(offset,'115px');
panel.hidden=false;portrait=true;height=110;virtSyncLowerPanelGeometry();assert.equal(offset,'110px');assert.equal(scroll,0); // fixed strip is outside scrollable player
virtPositionLowerPopup(popup,anchor);assert.equal(popup.style.left,'32px');assert.equal(popup.style.top,'424px');
anchor.isConnected=false;popup.style.top='untouched';virtPositionLowerPopup(popup,anchor);assert.equal(popup.style.top,'untouched');
"""
        result = subprocess.run([node, '-'], input=harness+code+tests, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
