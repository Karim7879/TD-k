package com.tdk.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

public class MainActivity extends Activity {
    private static final String APP_URL = "https://3nmxxxnjdxsoydwv7afngk.streamlit.app";
    private static final String BOT_URL = "https://t.me/TDK_Trade";

    private WebView web;
    private ProgressBar progress;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#0e1117"));

        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        root.addView(progress, new LinearLayout.LayoutParams(-1, 8));

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0e1117"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int value) {
                progress.setProgress(value);
                progress.setVisibility(value < 100 ? View.VISIBLE : View.INVISIBLE);
            }
        });

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                String host = request.getUrl().getHost();
                if (host != null && (host.endsWith(".streamlit.app") || host.endsWith(".streamlit.io"))) {
                    return false;
                }
                openExternal(request.getUrl().toString());
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request.isForMainFrame()) {
                    Toast.makeText(MainActivity.this,
                            "تعذر الاتصال، اضغط الزر مرة أخرى", Toast.LENGTH_LONG).show();
                }
            }
        });
        root.addView(web, new LinearLayout.LayoutParams(-1, 0, 1f));

        LinearLayout bar = new LinearLayout(this);
        bar.setBackgroundColor(Color.parseColor("#1e2130"));
        addTab(bar, "🏠\nالرئيسية", v -> open(""));
        addTab(bar, "💱\nالأسواق", v -> open("/Markets"));
        addTab(bar, "🎯\nالدقة", v -> open("/Accuracy"));
        addTab(bar, "🤖\nالبوت", v -> openExternal(BOT_URL));
        root.addView(bar, new LinearLayout.LayoutParams(-1, -2));

        setContentView(root);
        open("");
    }

    private void addTab(LinearLayout bar, String title, View.OnClickListener action) {
        TextView tab = new TextView(this);
        tab.setText(title);
        tab.setTextColor(Color.parseColor("#FFD700"));
        tab.setTextSize(13f);
        tab.setGravity(Gravity.CENTER);
        tab.setPadding(4, 16, 4, 16);
        tab.setOnClickListener(action);
        bar.addView(tab, new LinearLayout.LayoutParams(0, -2, 1f));
    }

    private void open(String page) {
        web.loadUrl(APP_URL + page + "?embed=true");
    }

    private void openExternal(String url) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception e) {
            Toast.makeText(this, "لا يوجد تطبيق لفتح الرابط", Toast.LENGTH_SHORT).show();
        }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }
}
