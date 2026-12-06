package com.studio3622.android;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.WindowInsets;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.File;
import java.io.FilterInputStream;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class StudioActivity extends Activity {
    private static final String HOST = "studio3622.local";
    private static final int OPEN_MEDIA = 1;
    private static final int EXPORT_FILE = 2;
    private static final Pattern STATIC_ASSET = Pattern.compile(
            "index\\.html|studio(?:-media)?\\.(?:css|js)|(?:art|fonts|media)/[a-z0-9_.-]+");
    private static final Pattern MEDIA_RANGE = Pattern.compile("bytes=(\\d{0,12})-(\\d{0,12})");

    private WebView web;
    private ValueCallback<Uri[]> mediaPicker;
    private File pendingExport;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        if (state != null && state.getString("export") != null) {
            pendingExport = new File(getCacheDir(), state.getString("export"));
        }
        web = new WebView(this);
        web.setBackgroundColor(Color.rgb(247, 230, 222));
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
                String path = url.getPath();
                if (!isStudioUrl(url) || path == null || path.length() < 2) return unavailable(404, "Not Found");
                if (path.startsWith("/api/voice")) return unavailable(503, "Chatterbox Unavailable");
                String name = path.substring(1);
                if (!STATIC_ASSET.matcher(name).matches()) return unavailable(404, "Not Found");
                try {
                    return serveAsset(name, request.getRequestHeaders());
                } catch (IOException error) {
                    return unavailable(404, "Not Found");
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                    FileChooserParams params) {
                if (mediaPicker != null) mediaPicker.onReceiveValue(null);
                mediaPicker = callback;
                String contentType = Arrays.asList(params.getAcceptTypes()).contains("video/*")
                        ? "video/*" : "audio/*";
                Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE).setType(contentType);
                try {
                    startActivityForResult(picker, OPEN_MEDIA);
                } catch (android.content.ActivityNotFoundException error) {
                    mediaPicker.onReceiveValue(null);
                    mediaPicker = null;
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

    private static WebResourceResponse unavailable(int status, String message) {
        return new WebResourceResponse("text/plain", "UTF-8", status, message,
                Collections.emptyMap(), null);
    }

    private WebResourceResponse serveAsset(String name, Map<String, String> headers) throws IOException {
        String extension = name.substring(name.lastIndexOf('.') + 1);
        String mime;
        switch (extension) {
            case "txt": mime = "text/plain"; break;
            case "html": mime = "text/html"; break;
            case "css": mime = "text/css"; break;
            case "js": mime = "text/javascript"; break;
            case "svg": mime = "image/svg+xml"; break;
            case "webp": mime = "image/webp"; break;
            case "woff2": mime = "font/woff2"; break;
            case "wav": mime = "audio/wav"; break;
            case "mp4": mime = "video/mp4"; break;
            default: return unavailable(404, "Not Found");
        }
        InputStream stream = getAssets().open(name);
        if (!mime.startsWith("audio/") && !mime.startsWith("video/")) {
            return new WebResourceResponse(mime, mime.startsWith("text/") ? "UTF-8" : null, stream);
        }

        long length = stream.available();
        Map<String, String> response = new HashMap<>();
        response.put("Accept-Ranges", "bytes");
        String range = null;
        for (Map.Entry<String, String> header : headers.entrySet()) {
            if ("Range".equalsIgnoreCase(header.getKey())) range = header.getValue();
        }
        if (range == null) {
            response.put("Content-Length", Long.toString(length));
            return new WebResourceResponse(mime, null, 200, "OK", response, stream);
        }

        Matcher bounds = MEDIA_RANGE.matcher(range);
        long start = length;
        long end = length - 1;
        if (bounds.matches()) {
            String first = bounds.group(1);
            String last = bounds.group(2);
            if (!first.isEmpty()) {
                start = Long.parseLong(first);
                if (!last.isEmpty()) end = Math.min(end, Long.parseLong(last));
            } else if (!last.isEmpty()) {
                start = Math.max(0, length - Long.parseLong(last));
            }
        }
        if (start > end) {
            stream.close();
            response.put("Content-Range", "bytes */" + length);
            return new WebResourceResponse(mime, null, 416, "Range Not Satisfiable", response, null);
        }
        try {
            long offset = start;
            while (offset > 0) {
                long skipped = stream.skip(offset);
                if (skipped == 0) throw new IOException("Asset ended before requested range");
                offset -= skipped;
            }
        } catch (IOException error) {
            stream.close();
            throw error;
        }
        long count = end - start + 1;
        response.put("Content-Range", "bytes " + start + "-" + end + "/" + length);
        response.put("Content-Length", Long.toString(count));
        return new WebResourceResponse(mime, null, 206, "Partial Content", response,
                new FilterInputStream(stream) {
                    private long remaining = count;

                    @Override
                    public int available() throws IOException {
                        return (int) Math.min(remaining, in.available());
                    }

                    @Override
                    public long skip(long size) throws IOException {
                        long skipped = in.skip(Math.min(size, remaining));
                        remaining -= skipped;
                        return skipped;
                    }

                    @Override
                    public int read() throws IOException {
                        if (remaining == 0) return -1;
                        int value = in.read();
                        if (value >= 0) remaining--;
                        return value;
                    }

                    @Override
                    public int read(byte[] buffer, int offset, int size) throws IOException {
                        if (size == 0) return 0;
                        if (remaining == 0) return -1;
                        int read = in.read(buffer, offset, (int) Math.min(size, remaining));
                        if (read > 0) remaining -= read;
                        return read;
                    }
                });
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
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
        if (request == OPEN_MEDIA && mediaPicker != null) {
            mediaPicker.onReceiveValue(uri == null ? null : new Uri[]{uri});
            mediaPicker = null;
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
        if (mediaPicker != null) mediaPicker.onReceiveValue(null);
        web.removeJavascriptInterface("StudioAndroid");
        web.destroy();
        super.onDestroy();
    }

    private final class StudioBridge {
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
