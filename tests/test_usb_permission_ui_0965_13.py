"""Contract tests for the permission-only path, without Android or USB."""
import pathlib
import shutil
import subprocess
import unittest

P = pathlib.Path(__file__).resolve().parents[1] / 'app/src/main/python/fredplayer_beta510.py'


class USBPermissionUITests(unittest.TestCase):
    def test_permission_only(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('Node.js unavailable')
        source = P.read_text(encoding='utf-8')
        start = source.index('let usbPermissionBusy=false;')
        end = source.index('async function usbInit()', start)
        js = r"""
const assert=require('node:assert/strict');
const els={usbAuthorize:{},usbRefreshDacs:{},usbDac:{value:'dac',options:[],append(x){this.options.push(x)}},usbAdvanced:{},usbResetSession:{},usbAuthorizationStatus:{}};
const usbEl=id=>els[id];let usbBusy=false,calls=[],responses=[],gate=null;
const document={createElement:()=>({})};
const usbWait=async()=>{};
async function respond(path,body){
 calls.push([path,body]);const v=responses.shift();
 if(v instanceof Error)throw v;
 if(v===null)return gate;
 return v;
}
const usbGet=(path)=>respond(path);
const usbPost=(path,body)=>respond(path,body);
const state=(granted,claimed=false)=>({devices:[{device_name:'dac',has_permission:granted}],interface_claimed:claimed});
"""
        js += source[start:end]
        js += r"""
(async()=>{
 responses=[state(false),{ok:true,state:'pending'},state(true)];
 await usbAuthorizeOnly();
 assert.deepEqual(calls.map(x=>x[0]),['/api/usb/devices','/api/usb/request-permission','/api/usb/devices']);
 assert.deepEqual(calls[1][1],{device_name:'dac'});
 assert.match(els.usbAuthorizationStatus.textContent,/accordée/);
 calls=[];responses=[state(true,true)];await usbAuthorizeOnly();
 assert.equal(calls.length,1);assert.match(els.usbAuthorizationStatus.textContent,/réservation existe déjà/);
 calls=[];responses=[state(false),{ok:true},...Array(30).fill(state(false))];await usbAuthorizeOnly();
 assert.match(els.usbAuthorizationStatus.textContent,/refus ou délai/);
 assert.equal(calls.filter(x=>x[0]==='/api/usb/request-permission').length,1);
 calls=[];responses=[state(false),{ok:true},{devices:[]}];await usbAuthorizeOnly();
 assert.match(els.usbAuthorizationStatus.textContent,/déconnecté/);
 calls=[];responses=[new Error('HTTP 500')];await usbAuthorizeOnly();
 assert.match(els.usbAuthorizationStatus.textContent,/HTTP 500/);
 calls=[];let release;gate=new Promise(r=>release=r);responses=[null];
 let pending=usbAuthorizeOnly();assert.equal(els.usbAdvanced.disabled,true);
 await usbAuthorizeOnly();await usbRefreshAuthorization();assert.equal(calls.length,1);
 release(state(true));await pending;assert.equal(els.usbAdvanced.disabled,false);
 assert.equal(calls.length,1);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        result = subprocess.run([node, '-'], input=js, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_advanced_keeps_explicit_claim(self):
        source = P.read_text(encoding='utf-8')
        start = source.index('async function usbStartWizard()')
        end = source.index('async function usbContinueWizard()', start)
        wizard = source[start:end]
        self.assertIn("confirm('Réserver le DAC USB ?", wizard)
        self.assertLess(wizard.index("confirm('Réserver"), wizard.index("usbPost('/api/usb/claim'"))
        self.assertIn("usbPost('/api/usb/release'", source[source.index('async function usbResetSession()'):source.index('let usbPermissionBusy=false;')])
        self.assertIn('id="usbAdvanced"', source)
        self.assertIn('onclick="usbAuthorizeOnly()"', source)
