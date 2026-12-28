package com.tdk.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private static final String APP_URL = "https://njdxsoydwv7afngk.streamlit.app";
    private static final String BOT_URL = "https://t.me/TDK_Trade";
    private static final String PRICE_URL = "https://api.gold-api.com/price/XAU";

    private WebView web;
    private TextView priceBar;
    private ProgressBar topProgress;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private Runnable priceTask;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#0e1117"));
        root.setLayoutParams(new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        priceBar = new TextView(this);
        priceBar.setText("جاري جلب السعر اللحظي...");
        priceBar.setTextColor(Color.parseColor("#FFD700"));
        priceBar.setTextSize(16f);
        priceBar.setGravity(Gravity.CENTER);
        priceBar.setPadding(16, 20, 16, 20);
        priceBar.setBackgroundColor(Color.parseColor("#1e2130"));
        priceBar.setOnClickListener(v -> {
            if (web != null) web.reload();
        });
        LinearLayout.LayoutParams barLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        root.addView(priceBar, barLp);

        topProgress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        topProgress.setMax(100);
        topProgress.setVisibility(View.GONE);
        LinearLayout.LayoutParams pLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 8);
        root.addView(topProgress, pLp);

        FrameLayout container = new FrameLayout(this);
        LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
        root.addView(container, cLp);

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int newProgress) {
                if (newProgress < 100) {
                    topProgress.setVisibility(View.VISIBLE);
                    topProgress.setProgress(newProgress);
                } else {
                    topProgress.setVisibility(View.GONE);
                }
            }
        });

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (url.startsWith("https://njdxsoydwv7afngk.streamlit.app")) {
                    return false;
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
                } catch (Exception ignored) {}
                return true;
            }
        });

        container.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        TextView botBtn = new TextView(this);
        botBtn.setText("T");
        botBtn.setTextSize(22f);
        botBtn.setGravity(Gravity.CENTER);
        botBtn.setBackgroundColor(Color.parseColor("#FFD700"));
        botBtn.setTextColor(Color.BLACK);
        botBtn.setElevation(8f);
        botBtn.setOnClickListener(v -> {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(BOT_URL)));
            } catch (Exception ignored) {}
        });
        FrameLayout.LayoutParams btnLp = new FrameLayout.LayoutParams(
                130, 130, Gravity.BOTTOM | Gravity.END);
        btnLp.setMargins(0, 0, 32, 32);
        container.addView(botBtn, btnLp);

        setContentView(root);
        web.loadUrl(APP_URL);

        priceTask = new Runnable() {
            @Override
            public void run() {
                fetchPrice();
                handler.postDelayed(this, 10000);
            }
        };
        handler.post(priceTask);
    }

    private void fetchPrice() {
        executor.execute(() -> {
            try {
                HttpURLConnection conn = (HttpURLConnection) new URL(PRICE_URL).openConnection();
                conn.setConnectTimeout(8000);
                conn.setReadTimeout(8000);
                conn.setRequestProperty("User-Agent", "TD-K-Android");
                int code = conn.getResponseCode();
                if (code == 200) {
                    BufferedReader br = new BufferedReader(new InputStreamReader(conn.getInputStream()));
                    StringBuilder sb = new StringBuilder();
                    String line;
                    while ((line = br.readLine()) != null) sb.append(line);
                    br.close();
                    conn.disconnect();
                    JSONObject obj = new JSONObject(sb.toString());
                    double price = obj.getDouble("price");
                    final String display = "XAU/USD  " + String.format(Locale.US, "%.2f", price) + " USD/oz - تحديث تلقائي (اضغط للتحديث)";
                    handler.post(() -> priceBar.setText(display));
                } else {
                    handler.post(() -> priceBar.setText("تعذر جلب السعر اللحظي - اضغط للتحديث"));
                }
            } catch (Exception e) {
                handler.post(() -> priceBar.setText("انتظار الاتصال بالسوق..."));
            }
        });
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        if (handler != null && priceTask != null) {
            handler.removeCallbacks(priceTask);
        }
        executor.shutdownNow();
        if (web != null) {
            web.destroy();
        }
        super.onDestroy();
    }
}
