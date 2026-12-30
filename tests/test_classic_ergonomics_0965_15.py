"""Presentation contracts and Node simulations, not graphical/device validation."""
import unittest
from test_contextual_playback_0965_14 import H, part, node_case, IDENTITY


class ClassicErgonomicsTests(unittest.TestCase):
    def test_actual_track_and_source_tech(self):
        code = (IDENTITY + part('function virt14TrackTechText(', 'function virt14SetArt(')
                + part('function virt15PlayingTitle(', 'function virt14RefreshCurrentView('))
        node_case(self, code + r"""
const s={active:true,transport:'PLAYING',title:'Real track',codec:'FLAC',bits:24,sample_rate:96000,bitrate:2845,
  native_rate:48000,native_bits:32};
for(const audio_engine of ['android','virtuoso']){
 const state={...s,audio_engine};
 assert.equal(virt15PlayingTitle(state),'Real track');
 assert.equal(virt14TrackTechText(state),'FLAC · 24 bits · 96 kHz · 2\u202f845 kb/s');
 assert.equal(virt15PlayingTitle({...state,transport:'PAUSED_PLAYBACK'}),'Real track');
}
assert.equal(virt15PlayingTitle({...s,active:false,transport:'STOPPED'}),'');
assert.equal(virt14TrackTechText({...s,active:false,transport:'STOPPED'}),'');
assert.equal(virt15PlayingTitle({active:false,gapless_prepare_state:'preparing'}),'Préparation…');
assert.equal(virt14TrackTechText({...s,codec:'Audio',bits:0,sample_rate:0,bitrate:null}),'');
assert.equal(virt14TrackTechText({...s,codec:'FLAC',bits:-1,sample_rate:'NaN',bitrate:Infinity}),'FLAC');
assert.equal(virt14TrackTechText(null),'');assert.equal(virt15PlayingTitle(null),'');
""", "const fmtRate=n=>String(n/1000)+' kHz';")

    def test_css_geometry_and_icon_containing_block(self):
        css = part('/* 0.965-15 — compact strip for consultation', '</style>')
        self.assertIn('position:relative!important;transform:none!important;', css)
        self.assertIn('svg.transport-icon{position:static!important;inset:auto!important;transform:none!important;', css)
        self.assertIn('grid-template-columns:repeat(5,minmax(0,1fr))', css)
        self.assertIn('grid-template-columns:repeat(3,minmax(0,1fr))', css)
        self.assertIn('.virt14-main .minileft{display:none!important}', css)
        self.assertIn('.virt14-main{display:flex!important;justify-content:center;order:0}', css)
        self.assertIn('#miniSeek{order:1}', css)
        self.assertIn('width:50px!important;height:50px!important', css)
        self.assertIn('justify-content:space-evenly!important', css)
        self.assertIn('flex:1 1 0;min-width:max-content!important', css)
        self.assertIn('virt14-consult #miniPlusPanel:not([hidden]) #virtPlayerActions{justify-content:flex-end!important}', css)
        self.assertIn('#virt14StopButton{margin-left:auto!important}', css)
        self.assertIn('--virt14-progress:23px;--virt14-main:43px;--virt14-bar-height:72px', css)
        for width in (320,360,390,412,699,700,760,761,800,900):
            # Declared no-inset geometry only; no rendering engine in this simulation.
            available = width - 12
            self.assertGreaterEqual(available - 132 - 44 - 8, 124)
            self.assertGreaterEqual((min(available,390)-16)/5, 50)

    def test_portrait_order_and_unique_commands(self):
        portrait = part("function virt9651ApplyPlayer(", "function virt9651Switch(")
        order = ['virt9651Artist','virt9651Album','virt9651Central','virt9651Volume','virt9651Track','virt9651Tech']
        self.assertEqual(sorted(order,key=lambda x:portrait.index('id="'+x+'"')),order)
        for ident in ('miniPrev','minipp','virt14StopButton','miniNext','miniPlus','miniSeek'):
            self.assertEqual(H.count('id="'+ident+'"'),1)
        for onclick in ('event.stopPropagation();prev()','event.stopPropagation();miniPlayPause()','stopit()','event.stopPropagation();nextTrack()'):
            self.assertIn('onclick="'+onclick+'"',part('<div id="miniplayer"','<dialog id="virtSearchDialog"'))

    def test_discography_artist_does_not_use_stale_browsing_id(self):
        code=part('async function virt15DiscographyArtist(', 'async function virtToggleDiscography(')
        node_case(self, code+r"""
(async()=>{
 assert.equal(await virt15DiscographyArtist('Playing'), 'play');assert.equal(calls.length,0);
 assert.equal(await virt15DiscographyArtist('Browsed'), 'browse');assert.equal(calls.length,0);
 assert.equal(await virt15DiscographyArtist('Other'), 'other');assert.equal(calls.length,1);
 assert.equal(calls[0][0],'/api/artists?group=albumartist');assert(!calls[0][1].method);
 assert.equal(await virt15DiscographyArtist('Duplicate'),null);
 assert.equal(await virt15DiscographyArtist('Unknown'),null);
 assert.equal(await virt15DiscographyArtist(''),null);
})().catch(e=>{console.error(e);process.exitCode=1});
""",r"""
let playingArtistId='play',playingArtistName='Playing',artistId='browse',artistName='Browsed',calls=[];
const fetch=async(...args)=>{calls.push(args);return {ok:true,json:async()=>[
 {id:'other',title:'Other'},{id:'1',title:'Duplicate'},{id:'2',title:'Duplicate'}]}};
""")

    def test_artist_header_restores_discography_not_transport(self):
        code=part('function setHeaderBrand(', 'function setHeaderAlbum(')
        node_case(self,code+r"""
setHeaderBrand('Artist');assert.equal(b.textContent,'Artist');b.onclick();assert.equal(disco,1);assert.equal(source,0);
view='artists';album=false;setHeaderBrand('Artist');b.onclick();assert.equal(disco,1);assert.equal(source,1);
""",r"""
let view='album',album=true,disco=0,source=0;
const b={setAttribute(){},removeAttribute(){}};
const document={getElementById:()=>b,body:{classList:{contains:()=>album}}};
function virt9651HeaderDiscography(){disco++}function toggleQuickSources(){source++}
""")
