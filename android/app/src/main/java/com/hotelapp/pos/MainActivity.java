package com.hotelapp.pos;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {
    private static final String SERVER_URL_KEY = "server_url";

    private WebView webView;
    private String serverUrl;
    private Uri serverOrigin;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        buildScreen();

        serverUrl = getPreferences(MODE_PRIVATE).getString(SERVER_URL_KEY, "");
        if (serverUrl.isEmpty()) {
            showServerDialog("", true);
        } else {
            connectToServer(serverUrl);
        }
    }

    private void buildScreen() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(246, 245, 240));

        LinearLayout toolbar = new LinearLayout(this);
        toolbar.setGravity(Gravity.CENTER_VERTICAL);
        toolbar.setPadding(dp(14), dp(8), dp(10), dp(8));
        toolbar.setBackgroundColor(Color.WHITE);

        TextView title = new TextView(this);
        title.setText("Hotel POS");
        title.setTextColor(Color.rgb(38, 61, 50));
        title.setTextSize(17);
        title.setTypeface(null, 1);
        toolbar.addView(title, new LinearLayout.LayoutParams(0, dp(42), 1));

        Button reload = toolbarButton("Reload");
        reload.setOnClickListener(view -> {
            if (webView.getUrl() == null && serverUrl != null) {
                loadHome();
            } else {
                webView.reload();
            }
        });
        toolbar.addView(reload);

        Button server = toolbarButton("Server");
        server.setOnClickListener(view -> showServerDialog(serverUrl, false));
        toolbar.addView(server);

        webView = new WebView(this);
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setSupportMultipleWindows(false);
        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri target = request.getUrl();
                if (isSameOrigin(target)) {
                    return false;
                }
                Toast.makeText(MainActivity.this, "Navigation outside the configured POS server was blocked", Toast.LENGTH_SHORT).show();
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    Toast.makeText(MainActivity.this, "Can't reach the POS server. Check Wi-Fi and the server address.", Toast.LENGTH_LONG).show();
                }
            }
        });

        root.addView(toolbar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(webView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        setContentView(root);
    }

    private Button toolbarButton(String label) {
        Button button = new Button(this);
        button.setText(label);
        button.setTextSize(12);
        button.setAllCaps(false);
        return button;
    }

    private void showServerDialog(String currentValue, boolean required) {
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setHint("http://192.168.1.25:8080");
        if (currentValue != null && !currentValue.isEmpty()) {
            input.setText(currentValue);
            input.setSelection(currentValue.length());
        }

        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("Connect to your POS")
                .setMessage("Enter the computer's address on this Wi-Fi network.")
                .setView(input)
                .setPositiveButton("Connect", null)
                .setNegativeButton(required ? "Exit" : "Cancel", (d, which) -> {
                    if (required) {
                        finish();
                    }
                })
                .create();
        dialog.setOnShowListener(ignored -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            String normalized = normalizeServerUrl(input.getText().toString());
            if (normalized == null) {
                input.setError("Enter an address like http://192.168.1.25:8080");
                return;
            }
            dialog.dismiss();
            connectToServer(normalized);
        }));
        dialog.setCancelable(!required);
        dialog.show();
    }

    private String normalizeServerUrl(String value) {
        String text = value == null ? "" : value.trim();
        Uri uri = Uri.parse(text);
        String scheme = uri.getScheme();
        String authority = uri.getEncodedAuthority();
        if (!("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme))
                || uri.getHost() == null
                || (authority != null && authority.contains("@"))
                || (uri.getPort() != -1 && (uri.getPort() < 1 || uri.getPort() > 65535))
                || (uri.getPath() != null && !uri.getPath().isEmpty() && !"/".equals(uri.getPath()))
                || uri.getQuery() != null
                || uri.getFragment() != null) {
            return null;
        }
        return uri.buildUpon().path("").build().toString().replaceAll("/+$", "");
    }

    private void connectToServer(String address) {
        String normalized = normalizeServerUrl(address);
        if (normalized == null) {
            showServerDialog("", true);
            return;
        }
        serverUrl = normalized;
        serverOrigin = Uri.parse(normalized);
        getPreferences(MODE_PRIVATE).edit().putString(SERVER_URL_KEY, serverUrl).apply();
        loadHome();
    }

    private void loadHome() {
        if (serverUrl != null && webView != null) {
            webView.loadUrl(serverUrl + "/");
        }
    }

    private boolean isSameOrigin(Uri target) {
        return serverOrigin != null
                && serverOrigin.getScheme().equalsIgnoreCase(target.getScheme())
                && serverOrigin.getHost().equalsIgnoreCase(target.getHost())
                && effectivePort(serverOrigin) == effectivePort(target);
    }

    private int effectivePort(Uri uri) {
        if (uri.getPort() != -1) {
            return uri.getPort();
        }
        return "https".equalsIgnoreCase(uri.getScheme()) ? 443 : 80;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
