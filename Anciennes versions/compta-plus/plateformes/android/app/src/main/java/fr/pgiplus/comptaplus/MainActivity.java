package fr.pgiplus.comptaplus;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.WindowInsets;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.Toast;

import androidx.webkit.WebViewAssetLoader;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.OutputStream;
import android.util.Base64;
import java.util.Collections;

public class MainActivity extends Activity {
    private static final String ORIGIN = "https://appassets.androidplatform.net";
    private static final String APP = ORIGIN + "/assets/index.html";
    private static final int IMPORT = 1;
    private static final int EXPORT = 2;
    private ValueCallback<Uri[]> pendingImport;
    private byte[] pendingExport;
    private ReleaseReminder releaseReminder;

    @Override
    protected void onResume() {
        super.onResume();
        releaseReminder.start();
    }

    @Override
    protected void onPause() {
        releaseReminder.stop();
        super.onPause();
    }

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        releaseReminder = new ReleaseReminder(this);
        WebView web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        FrameLayout container = new FrameLayout(this);
        container.setBackgroundColor(Color.rgb(20, 38, 61));
        container.addView(web, new FrameLayout.LayoutParams(-1, -1));
        container.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                Insets edges = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                view.setPadding(edges.left, edges.top, edges.right, edges.bottom);
            } else {
                view.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            }
            return insets;
        });
        setContentView(container);
        WebViewAssetLoader assets = new WebViewAssetLoader.Builder()
            .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this)).build();
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri url = request.getUrl();
                if (APP.equals(url.buildUpon().fragment(null).build().toString())) return false;
                if (request.hasGesture() && "https".equals(url.getScheme())) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, url)); }
                    catch (ActivityNotFoundException ignored) { }
                }
                return true;
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                WebResourceResponse resource = assets.shouldInterceptRequest(request.getUrl());
                if (resource != null) {
                    String path = request.getUrl().getPath();
                    if (path.endsWith(".js")) resource.setMimeType("text/javascript");
                    if (path.endsWith(".wasm")) {
                        resource.setMimeType("application/wasm");
                        resource.setEncoding(null);
                    }
                    if (APP.equals(request.getUrl().toString())) {
                        resource.setResponseHeaders(Collections.singletonMap("Content-Security-Policy",
                            "default-src 'self'; connect-src 'self' https:; script-src 'self' 'wasm-unsafe-eval'; "
                          + "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                          + "object-src 'none'; base-uri 'none'; frame-src 'none'"));
                    }
                    return resource;
                }
                Uri url = request.getUrl();
                if ("https".equals(url.getScheme()) && !"appassets.androidplatform.net".equals(url.getHost())
                        && "GET".equals(request.getMethod()) && !request.isForMainFrame()) {
                    return new WebResourceResponse("text/plain", "utf-8", new ByteArrayInputStream(new byte[0]));
                }
                return new WebResourceResponse("text/plain", "utf-8", new ByteArrayInputStream(new byte[0]));
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> result,
                                             FileChooserParams params) {
                if (pendingImport != null) pendingImport.onReceiveValue(null);
                pendingImport = result;
                try {
                    Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("*/*");
                    startActivityForResult(picker, IMPORT);
                } catch (ActivityNotFoundException exception) {
                    pendingImport = null;
                    result.onReceiveValue(null);
                    notifyUser("Le gestionnaire de fichiers est indisponible.");
                }
                return true;
            }
        });
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            WebViewCompat.addWebMessageListener(web, "ComptaPlusAndroid", Collections.singleton(ORIGIN),
                (view, message, source, mainFrame, reply) -> {
                    if (mainFrame) requestExport(message.getData());
                });
        }
        web.loadUrl(APP);
    }

    private void requestExport(String message) {
        if (message == null || message.length() > 96000000) {
            notifyUser("La copie est trop volumineuse.");
            return;
        }
        if (pendingExport != null) return;
        try {
            JSONObject export = new JSONObject(message);
            if ("check-update".equals(export.optString("action"))) {
                releaseReminder.checkManually();
                return;
            }
            if ("open-link".equals(export.optString("action"))) {
                Uri url = Uri.parse(export.getString("url"));
                if ("https".equals(url.getScheme()) && url.getHost() != null) {
                    startActivity(new Intent(Intent.ACTION_VIEW, url));
                }
                return;
            }
            String name = export.getString("name");
            if (name.length() > 180 || name.equals(".") || name.equals("..") || name.contains("/") || name.contains("\\") || name.contains("\n")) return;
            Intent picker = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType(name.endsWith(".json") ? "application/json" : "application/octet-stream")
                .putExtra(Intent.EXTRA_TITLE, name);
            pendingExport = Base64.decode(export.getString("base64"), Base64.DEFAULT);
            startActivityForResult(picker, EXPORT);
        } catch (JSONException | IllegalArgumentException | ActivityNotFoundException exception) {
            pendingExport = null;
            notifyUser("L’export a échoué.");
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == IMPORT && pendingImport != null) {
            ValueCallback<Uri[]> callback = pendingImport;
            pendingImport = null;
            callback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
        }
        if (request == EXPORT && pendingExport != null) {
            byte[] bytes = pendingExport;
            pendingExport = null;
            if (result != RESULT_OK || data == null || data.getData() == null) return;
            try (OutputStream output = getContentResolver().openOutputStream(data.getData())) {
                if (output == null) throw new IOException("Destination indisponible");
                output.write(bytes);
                notifyUser("Fichier exporté.");
            } catch (IOException | SecurityException exception) {
                notifyUser("Impossible d’enregistrer le fichier.");
            }
        }
    }

    private void notifyUser(String message) {
        Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
    }
}
