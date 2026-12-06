package com.studio3622.android;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;
import android.view.WindowInsets;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.Arrays;
import java.util.List;

public final class StudioActivity extends Activity {
    private static final String HOST = "studio3622.local";
    private static final int OPEN_AUDIO = 1;
    private static final int EXPORT_FILE = 2;
    private static final List<String> ASSETS = Arrays.asList("index.html", "studio.css", "studio.js");

    private WebView web;
    private TextToSpeech speech;
    private boolean speechReady;
    private ValueCallback<Uri[]> audioPicker;
    private File pendingExport;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        if (state != null && state.getString("export") != null) {
            pendingExport = new File(getCacheDir(), state.getString("export"));
        }
        speech = new TextToSpeech(this, status -> speechReady = status == TextToSpeech.SUCCESS);
        web = new WebView(this);
        web.setBackgroundColor(Color.rgb(18, 22, 20));
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(true);
        web.addJavascriptInterface(new StudioBridge(), "StudioAndroid");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !isStudioUrl(request.getUrl());
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                Uri url = request.getUrl();
                String name = url.getLastPathSegment();
                if (!isStudioUrl(url) || name == null || !ASSETS.contains(name)) {
                    return new WebResourceResponse("text/plain", "UTF-8", null);
                }
                String type = name.endsWith(".js") ? "text/javascript"
                        : name.endsWith(".css") ? "text/css" : "text/html";
                try {
                    return new WebResourceResponse(type, "UTF-8", getAssets().open(name));
                } catch (IOException error) {
                    return new WebResourceResponse("text/plain", "UTF-8", null);
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                    FileChooserParams params) {
                if (audioPicker != null) audioPicker.onReceiveValue(null);
                audioPicker = callback;
                Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE).setType("audio/*");
                try {
                    startActivityForResult(picker, OPEN_AUDIO);
                } catch (android.content.ActivityNotFoundException error) {
                    audioPicker.onReceiveValue(null);
                    audioPicker = null;
                    showStatus("اختيار الملفات غير متاح على هذا الجهاز.");
                }
                return true;
            }
        });
        web.setOnApplyWindowInsetsListener((view, insets) -> {
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars());
                int keyboard = insets.getInsets(WindowInsets.Type.ime()).bottom;
                view.setPadding(bars.left, bars.top, bars.right, Math.max(bars.bottom, keyboard));
            }
            return insets;
        });
        setContentView(web);
        web.loadUrl("https://" + HOST + "/index.html");
    }

    private static boolean isStudioUrl(Uri url) {
        return "https".equals(url.getScheme()) && HOST.equals(url.getHost());
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if (pendingExport != null) state.putString("export", pendingExport.getName());
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        Uri uri = result == RESULT_OK && data != null ? data.getData() : null;
        if (request == OPEN_AUDIO && audioPicker != null) {
            audioPicker.onReceiveValue(uri == null ? null : new Uri[]{uri});
            audioPicker = null;
        }
        if (request == EXPORT_FILE) {
            File contents = pendingExport;
            pendingExport = null;
            if (contents == null) return;
            try {
                if (uri == null) return;
                try (FileInputStream input = new FileInputStream(contents);
                        OutputStream output = getContentResolver().openOutputStream(uri)) {
                    if (output == null) throw new IOException("Output unavailable");
                    byte[] buffer = new byte[8192];
                    for (int size; (size = input.read(buffer)) != -1;) {
                        output.write(buffer, 0, size);
                    }
                }
                showStatus("انحفظ الملف.");
            } catch (IOException | SecurityException error) {
                showStatus("تعذّر حفظ الملف.");
            } finally {
                contents.delete();
            }
        }
    }

    private void showStatus(String message) {
        web.evaluateJavascript("showStatus(" + org.json.JSONObject.quote(message) + ")", null);
    }

    @Override
    protected void onDestroy() {
        if (audioPicker != null) audioPicker.onReceiveValue(null);
        if (speech != null) speech.shutdown();
        web.removeJavascriptInterface("StudioAndroid");
        web.destroy();
        super.onDestroy();
    }

    private final class StudioBridge {
        @JavascriptInterface
        public void speak(String text) {
            runOnUiThread(() -> {
                if (!speechReady || (speech.setLanguage(Locale.forLanguageTag("ar-KW")) < 0
                        && speech.setLanguage(Locale.forLanguageTag("ar")) < 0)) {
                    showStatus("ثبّت صوت عربي من إعدادات تحويل النص إلى كلام في أندرويد.");
                    return;
                }
                speech.stop();
                int limit = TextToSpeech.getMaxSpeechInputLength() - 1;
                for (int start = 0; start < text.length();) {
                    int end = Math.min(start + limit, text.length());
                    if (end < text.length()) {
                        int space = text.lastIndexOf(' ', end);
                        if (space > start) end = space + 1;
                        else if (Character.isHighSurrogate(text.charAt(end - 1))) end--;
                    }
                    if (speech.speak(text.substring(start, end), TextToSpeech.QUEUE_ADD,
                            null, "studio-" + start) == TextToSpeech.ERROR) {
                        showStatus("تعذّرت قراءة النص.");
                        return;
                    }
                    start = end;
                }
            });
        }

        @JavascriptInterface
        public void stop() {
            runOnUiThread(() -> { if (speechReady) speech.stop(); });
        }

        @JavascriptInterface
        public void exportFile(String name, String mime, String contents) {
            runOnUiThread(() -> {
                if (pendingExport != null) return;
                Intent picker = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE).setType(mime)
                        .putExtra(Intent.EXTRA_TITLE, name);
                try {
                    pendingExport = File.createTempFile("studio-export-", ".tmp", getCacheDir());
                    try (FileOutputStream output = new FileOutputStream(pendingExport)) {
                        output.write(contents.getBytes(StandardCharsets.UTF_8));
                    }
                    startActivityForResult(picker, EXPORT_FILE);
                } catch (IOException | android.content.ActivityNotFoundException error) {
                    if (pendingExport != null) pendingExport.delete();
                    pendingExport = null;
                    showStatus("تعذّر فتح نافذة حفظ الملف.");
                }
            });
        }
    }
}
