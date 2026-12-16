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
        registerPlugin(ExoPlayerPlugin.class);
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

# --- Native video player (Media3 / ExoPlayer)
open(f'{pkgdir}/ExoPlayerPlugin.java', 'w').write("""package com.kjjtv.player;

import android.content.Intent;
import android.content.SharedPreferences;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "ExoPlayer")
public class ExoPlayerPlugin extends Plugin {
    @PluginMethod
    public void play(PluginCall call) {
        String url = call.getString("url");
        if (url == null) { call.reject("no_url"); return; }
        Intent i = new Intent(getContext(), PlayerActivity.class);
        i.putExtra("url", url);
        i.putExtra("title", call.getString("title", ""));
        i.putExtra("kind", call.getString("kind", "auto"));
        i.putExtra("audioLang", call.getString("audioLang", "en"));
        i.putExtra("subLang", call.getString("subLang", "en"));
        i.putExtra("subs", Boolean.TRUE.equals(call.getBoolean("subs", false)));
        i.putExtra("live", Boolean.TRUE.equals(call.getBoolean("live", false)));
        i.putExtra("ffmpeg", Boolean.TRUE.equals(call.getBoolean("ffmpeg", false)));
        i.putExtra("dolby", Boolean.TRUE.equals(call.getBoolean("dolby", true)));
        Double st = call.getDouble("start", 0.0);
        i.putExtra("start", st == null ? 0L : st.longValue());
        startActivityForResult(call, i, "playResult");
    }

    @PluginMethod
    public void lastCrash(PluginCall call) {
        SharedPreferences sp = getContext().getSharedPreferences("kjjtv", 0);
        JSObject o = new JSObject();
        o.put("text", sp.getString("crash", ""));
        sp.edit().remove("crash").apply();
        call.resolve(o);
    }

    @ActivityCallback
    private void playResult(PluginCall call, ActivityResult result) {
        if (call == null) return;
        JSObject o = new JSObject();
        Intent d = result.getData();
        o.put("pos", d != null ? d.getLongExtra("pos", 0L) : 0L);
        o.put("dur", d != null ? d.getLongExtra("dur", 0L) : 0L);
        o.put("ended", d != null && d.getBooleanExtra("ended", false));
        o.put("error", d != null ? d.getStringExtra("error") : null);
        call.resolve(o);
    }
}
""")

open(f'{pkgdir}/PlayerActivity.java', 'w').write("""package com.kjjtv.player;

import android.app.Activity;
import android.app.UiModeManager;
import android.content.Context;
import android.content.Intent;
import android.content.res.Configuration;
import android.media.AudioFormat;
import android.os.Bundle;
import android.os.Handler;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.Toast;
import java.util.ArrayList;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.Tracks;
import androidx.media3.datasource.DefaultHttpDataSource;
import androidx.media3.datasource.HttpDataSource;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.mediacodec.MediaCodecSelector;
import androidx.media3.exoplayer.video.VideoRendererEventListener;
import androidx.media3.exoplayer.audio.AudioCapabilities;
import androidx.media3.exoplayer.audio.AudioSink;
import androidx.media3.exoplayer.audio.DefaultAudioSink;
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory;
import androidx.media3.exoplayer.trackselection.DefaultTrackSelector;
import androidx.media3.ui.PlayerView;

public class PlayerActivity extends Activity {
    private ExoPlayer player;
    private PlayerView view;
    private boolean done = false;
    private boolean ended = false;
    private String error = null;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        final Thread.UncaughtExceptionHandler prevH = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler(new Thread.UncaughtExceptionHandler() {
            @Override
            public void uncaughtException(Thread t, Throwable ex) {
                try {
                    java.io.StringWriter sw = new java.io.StringWriter();
                    ex.printStackTrace(new java.io.PrintWriter(sw));
                    String s = sw.toString();
                    if (s.length() > 1200) s = s.substring(0, 1200);
                    getSharedPreferences("kjjtv", 0).edit().putString("crash", s).commit();
                } catch (Throwable x) { }
                if (prevH != null) prevH.uncaughtException(t, ex);
            }
        });
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        view = new PlayerView(this);
        view.setShowBuffering(PlayerView.SHOW_BUFFERING_WHEN_PLAYING);
        view.setControllerShowTimeoutMs(4000);
        view.setBackgroundColor(0xFF000000);
        setContentView(view);
        hideSystem();

        Intent in = getIntent();
        String url = in.getStringExtra("url");
        String kind = in.getStringExtra("kind");
        String al = in.getStringExtra("audioLang");
        String sl = in.getStringExtra("subLang");
        boolean subs = in.getBooleanExtra("subs", false);
        boolean live = in.getBooleanExtra("live", false);
        boolean ffmpeg = in.getBooleanExtra("ffmpeg", false);
        boolean isTv = false;
        try {
            UiModeManager um = (UiModeManager) getSystemService(UI_MODE_SERVICE);
            isTv = um != null && um.getCurrentModeType() == Configuration.UI_MODE_TYPE_TELEVISION;
        } catch (Throwable t) { }
        final boolean forceDolby = isTv && in.getBooleanExtra("dolby", true);
        boolean se = false;
        try { se = AudioCapabilities.getCapabilities(this).supportsEncoding(AudioFormat.ENCODING_E_AC3); } catch (Throwable t) { }
        final boolean sysEac3 = se;
        final boolean tvFlag = isTv;
        final boolean ffFlag = ffmpeg;
        long start = in.getLongExtra("start", 0L);

        DefaultTrackSelector ts = new DefaultTrackSelector(this);
        DefaultTrackSelector.Parameters.Builder pb = ts.buildUponParameters();
        if (al != null) pb.setPreferredAudioLanguage(al);
        if (sl != null) pb.setPreferredTextLanguage(sl);
        pb.setTrackTypeDisabled(C.TRACK_TYPE_TEXT, !subs);
        pb.setConstrainAudioChannelCountToDeviceCapabilities(false);
        pb.setExceedRendererCapabilitiesIfNecessary(true);
        ts.setParameters(pb);

        DefaultHttpDataSource.Factory http = new DefaultHttpDataSource.Factory()
            .setAllowCrossProtocolRedirects(true)
            .setConnectTimeoutMs(15000)
            .setReadTimeoutMs(20000)
            .setUserAgent("Mozilla/5.0 (Linux; Android 11; SHIELD Android TV) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36");
        DefaultRenderersFactory rf = new DefaultRenderersFactory(this) {
            @Override
            protected void buildVideoRenderers(Context context, int extensionRendererMode, MediaCodecSelector selector,
                    boolean enableDecoderFallback, Handler handler, VideoRendererEventListener listener,
                    long allowedJoiningTimeMs, ArrayList<Renderer> out) {
                // Only the audio part of the FFmpeg add-on is used; its video part does not match this player version.
                super.buildVideoRenderers(context, DefaultRenderersFactory.EXTENSION_RENDERER_MODE_OFF, selector,
                    enableDecoderFallback, handler, listener, allowedJoiningTimeMs, out);
            }

            @Override
            protected AudioSink buildAudioSink(Context context, boolean enableFloatOutput, boolean enableAudioTrackPlaybackParams) {
                if (!forceDolby) return super.buildAudioSink(context, enableFloatOutput, enableAudioTrackPlaybackParams);
                AudioCapabilities caps = new AudioCapabilities(new int[] {
                    AudioFormat.ENCODING_PCM_16BIT, AudioFormat.ENCODING_AC3,
                    AudioFormat.ENCODING_E_AC3, AudioFormat.ENCODING_E_AC3_JOC }, 8);
                return new DefaultAudioSink.Builder(context)
                    .setAudioCapabilities(caps)
                    .setEnableFloatOutput(enableFloatOutput)
                    .setEnableAudioTrackPlaybackParams(enableAudioTrackPlaybackParams)
                    .build();
            }
        };
        rf.setEnableDecoderFallback(true);
        rf.setExtensionRendererMode(ffmpeg ? DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON : DefaultRenderersFactory.EXTENSION_RENDERER_MODE_OFF);

        player = new ExoPlayer.Builder(this, rf)
            .setTrackSelector(ts)
            .setMediaSourceFactory(new DefaultMediaSourceFactory(this).setDataSourceFactory(http))
            .build();
        view.setPlayer(player);

        MediaItem.Builder mb = new MediaItem.Builder().setUri(url);
        if ("hls".equals(kind)) mb.setMimeType(MimeTypes.APPLICATION_M3U8);
        player.setMediaItem(mb.build());
        if (start > 5 && !live) player.seekTo(start * 1000L);

        player.addListener(new Player.Listener() {
            @Override
            public void onPlaybackStateChanged(int state) {
                if (state == Player.STATE_ENDED) { ended = true; finishWithResult(); }
            }
            @Override
            public void onTracksChanged(Tracks tracks) {
                StringBuilder sb = new StringBuilder("build 9 | tv=" + tvFlag + " dolby=" + forceDolby + " systemEAC3=" + sysEac3 + " ffmpeg=" + ffFlag + " | Audio: ");
                boolean any = false;
                boolean playing = false;
                for (Tracks.Group g : tracks.getGroups()) {
                    if (g.getType() != C.TRACK_TYPE_AUDIO) continue;
                    any = true;
                    androidx.media3.common.Format f = g.getMediaTrackGroup().getFormat(0);
                    String m = f.sampleMimeType == null ? "?" : f.sampleMimeType.replace("audio/", "");
                    if (g.isSelected()) playing = true;
                    sb.append(m).append(g.isSelected() ? " (playing)" : g.isSupported() ? "" : " (unsupported)").append("  ");
                }
                if (any && playing) return;
                if (!any) sb.append("no audio track in this file");
                Toast.makeText(PlayerActivity.this, sb.toString(), Toast.LENGTH_LONG).show();
            }
            @Override
            public void onPlayerError(PlaybackException e) {
                Throwable c = e.getCause();
                String extra = "";
                if (c instanceof HttpDataSource.InvalidResponseCodeException) {
                    extra = "\\nServer answered HTTP " + ((HttpDataSource.InvalidResponseCodeException) c).responseCode;
                } else if (c != null) {
                    extra = "\\n" + c.getClass().getSimpleName() + ": " + c.getMessage();
                }
                error = e.getErrorCodeName() + extra;
                view.setCustomErrorMessage("Can't play this in the Android player\\n" + error + "\\n\\nPress Back to return");
            }
        });
        player.prepare();
        player.setPlayWhenReady(true);
    }

    private void hideSystem() {
        getWindow().getDecorView().setSystemUiVisibility(
            View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
            | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }

    private void finishWithResult() {
        if (done) return;
        done = true;
        Intent r = new Intent();
        long pos = 0, dur = 0;
        if (player != null) {
            pos = Math.max(0, player.getCurrentPosition() / 1000L);
            long d = player.getDuration();
            dur = d == C.TIME_UNSET ? 0 : d / 1000L;
        }
        if (ended && dur > 0) pos = dur;
        r.putExtra("pos", pos);
        r.putExtra("dur", dur);
        r.putExtra("ended", ended);
        if (error != null) r.putExtra("error", error);
        setResult(RESULT_OK, r);
        finish();
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent e) {
        if (view != null && view.dispatchKeyEvent(e)) return true;
        return super.dispatchKeyEvent(e);
    }

    @Override
    public void onBackPressed() {
        finishWithResult();
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideSystem();
    }

    @Override
    protected void onStop() {
        super.onStop();
        if (player != null) player.pause();
    }

    @Override
    protected void onDestroy() {
        if (player != null) { player.release(); player = null; }
        super.onDestroy();
    }
}
""")

# manifest: register the player activity, allow http redirects from the video server
mp = f'{base}/AndroidManifest.xml'
m = open(mp).read()
if 'PlayerActivity' not in m:
    m = m.replace('</application>',
        '    <activity android:name=".PlayerActivity" android:exported="false"\n'
        '        android:configChanges="orientation|screenSize|keyboardHidden|smallestScreenSize|screenLayout|uiMode"\n'
        '        android:theme="@android:style/Theme.Black.NoTitleBar.Fullscreen" />\n'
        '    </application>', 1)
if 'usesCleartextTraffic' not in m:
    m = m.replace('<application', '<application android:usesCleartextTraffic="true"', 1)
open(mp, 'w').write(m)

# gradle: add Media3 dependencies
gp = 'android/app/build.gradle'
g = open(gp).read()
if 'media3-exoplayer' not in g:
    deps = ('dependencies {\n'
        '    implementation "androidx.media3:media3-exoplayer:1.3.1"\n'
        '    implementation "androidx.media3:media3-exoplayer-hls:1.3.1"\n'
        '    implementation "androidx.media3:media3-datasource:1.3.1"\n'
        '    implementation "androidx.media3:media3-ui:1.3.1"\n'
        '    implementation "org.jellyfin.media3:media3-ffmpeg-decoder:1.3.1+1"\n')
    g = g.replace('dependencies {\n', deps + '    coreLibraryDesugaring "com.android.tools:desugar_jdk_libs:2.0.4"\n', 1)
    if 'coreLibraryDesugaringEnabled' not in g:
        g = g.replace('android {\n', 'android {\n    compileOptions {\n        coreLibraryDesugaringEnabled true\n    }\n', 1)
    open(gp, 'w').write(g)
print('native player patched')

