#!/usr/bin/env python3
"""Synchronise et contrôle tous les libellés de version courante."""
from pathlib import Path
import re,sys
root=Path(__file__).resolve().parents[1]
props=dict(x.split('=',1) for x in (root/'version.properties').read_text().splitlines() if '=' in x and not x.startswith('#'))
v=props['androidVersion']; series=props['productSeries']; name=f'Beta{series}'; label=f'{name} · APK_{v}'
p=root/'app/src/main/python/fredplayer_beta510.py'; original=p.read_text(encoding='utf8'); s=original
s=re.sub(r'^VERSION=[^\n]*',f'VERSION="{name}"',s,count=1,flags=re.M)
s=re.sub(r'^ANDROID_BUILD=[^\n]*',f'ANDROID_BUILD="APK_{v}"',s,count=1,flags=re.M)
s=re.sub(r"const FP_VERSION='[^']*';",f"const FP_VERSION='{label}';",s,count=1)
s=re.sub(r'<div class="version">\([^<]*\)</div>',f'<div class="version">({label})</div>',s,count=1)
# Replace only visible release labels, not historical step identifiers in comments.
s=re.sub(r'MP3F Beta5\.10 · APK_0\.864',f'MP3F {label}',s)
# Splash is rendered from the current backend version rather than a pasted literal.
s=s.replace('<div class="fp-splash-tagline">MelomaniaPlayer3F — Form, Fun &amp; Function</div>',f'<div class="fp-splash-tagline">MelomaniaPlayer3F — Form, Fun &amp; Function · {label}</div>')
if '--check' in sys.argv:
    if s!=original: sys.exit('ERREUR: affichages de version non synchronisés. Lancez --sync.')
    expected=f'Beta{series}-APK_{v}'
    gradle=(root/'app/build.gradle').read_text()
    assert 'versionName "Beta${productSeries}-APK_${androidVersion}"' in gradle
    assert 'getPackageVersion()' in (root/'app/src/main/java/fr/fredbottaro/ultimateaudio/MainActivity.java').read_text()
    assert 'apk_name="MP3FD_Beta${product_series}_APK_${android_version}.apk"' in (root/'build-apk.sh').read_text()
    assert '_CURRENT_BUILD_LABEL = f"Virtuoso {VERSION} · {ANDROID_BUILD}"' in original
    assert "HTML_SETTINGS = HTML_SETTINGS.replace('__VIRTUOSO_CURRENT_BUILD__', _CURRENT_BUILD_LABEL)" in original
    assert "HTML_DIAGNOSTIC = HTML_DIAGNOSTIC.replace('__VIRTUOSO_CURRENT_BUILD__', _CURRENT_BUILD_LABEL)" in original
    assert original.count('__VIRTUOSO_CURRENT_BUILD__') == 4  # two templates + two substitutions
    print('Versions Android synchronisées:',expected)
else:
    if s!=original: p.write_text(s,encoding='utf8')
    print('Version unique:',label)
