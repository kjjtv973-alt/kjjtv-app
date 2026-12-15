import os, shutil
from PIL import Image

base = 'android/app/src/main'
pkgdir = f'{base}/java/com/kjjtv/player'
os.makedirs(pkgdir, exist_ok=True)

open(f'{pkgdir}/MainActivity.java', 'w').write('''package com.kjjtv.player;

import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(OpenWithPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
''')

open(f'{pkgdir}/OpenWithPlugin.java', 'w').write('''package com.kjjtv.player;

import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.net.Uri;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "OpenWith")
public class OpenWithPlugin extends Plugin {
    @PluginMethod
    public void openStream(PluginCall call) {
        String url = call.getString("url");
        String pkg = call.getString("package", "org.videolan.vlc");
        if (url == null) { call.reject("no_url"); return; }
        try {
            Intent i = new Intent(Intent.ACTION_VIEW);
            i.setDataAndType(Uri.parse(url), "video/*");
            i.setPackage(pkg);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            getContext().startActivity(i);
            call.resolve();
        } catch (ActivityNotFoundException e) {
            call.reject("not_installed");
        } catch (Exception e) {
            call.reject("failed");
        }
    }
}
''')

# --- manifest: Fire TV / Android TV support
mp = f'{base}/AndroidManifest.xml'
m = open(mp).read()
if 'LEANBACK_LAUNCHER' not in m:
    m = m.replace('<application',
        '<uses-feature android:name="android.software.leanback" android:required="false" />\n'
        '    <uses-feature android:name="android.hardware.touchscreen" android:required="false" />\n'
        '    <queries><package android:name="org.videolan.vlc" /></queries>\n'
        '    <application', 1)
    m = m.replace('<application', '<application android:banner="@drawable/banner"', 1)
    m = m.replace('</intent-filter>',
        '</intent-filter>\n'
        '            <intent-filter>\n'
        '                <action android:name="android.intent.action.MAIN" />\n'
        '                <category android:name="android.intent.category.LEANBACK_LAUNCHER" />\n'
        '            </intent-filter>', 1)
    open(mp, 'w').write(m)

# --- icons and TV banner from logo.png
logo = Image.open('logo.png').convert('RGBA')
def canvas(w, h, scale):
    c = Image.new('RGBA', (w, h), (7, 9, 15, 255))
    l = logo.copy()
    l.thumbnail((int(w * scale), int(h * scale)), Image.LANCZOS)
    c.paste(l, ((w - l.width) // 2, (h - l.height) // 2), l)
    return c.convert('RGB')

res = f'{base}/res'
shutil.rmtree(f'{res}/mipmap-anydpi-v26', ignore_errors=True)
for d, s in {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144, 'xxxhdpi': 192}.items():
    p = f'{res}/mipmap-{d}'
    os.makedirs(p, exist_ok=True)
    for f in os.listdir(p):
        if f.startswith('ic_launcher'):
            os.remove(os.path.join(p, f))
    for n in ('ic_launcher.png', 'ic_launcher_round.png', 'ic_launcher_foreground.png'):
        canvas(s, s, 0.92).save(f'{p}/{n}')
os.makedirs(f'{res}/drawable', exist_ok=True)
canvas(320, 180, 0.9).save(f'{res}/drawable/banner.png')
print('patched OK')
