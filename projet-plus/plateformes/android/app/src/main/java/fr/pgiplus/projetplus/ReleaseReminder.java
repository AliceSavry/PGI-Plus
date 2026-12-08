package fr.pgiplus.projetplus;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.URL;
import java.nio.charset.StandardCharsets;

import javax.net.ssl.HttpsURLConnection;

final class ReleaseReminder {
    private static final long INTERVAL = 30 * 60 * 1000;
    private static final int MAX_BYTES = 1024 * 1024;
    private static final String API = "https://api.github.com/repos/AliceSavry/PGI-Plus/releases?per_page=30";
    private static final String DOWNLOAD = "https://alicesavry.github.io/PGI-Plus/#projet-plus";
    private static final String PREFIX = "projet-plus-multiplateforme-v";
    private final Activity activity;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable timer = this::check;
    private boolean running;
    private boolean checking;
    private boolean manual;
    private long nextCheck;
    private static final String LAST_OFFERED = "derniere-version-signalee";
    private final SharedPreferences notifications;
    private int offered = -1;

    ReleaseReminder(Activity activity) {
        this.activity = activity;
        this.notifications = activity.getSharedPreferences("mises-a-jour", Activity.MODE_PRIVATE);
    }

    void start() {
        running = true;
        handler.postDelayed(timer, Math.max(1000, nextCheck - SystemClock.elapsedRealtime()));
    }

    void stop() {
        running = false;
        handler.removeCallbacks(timer);
    }

    void checkManually() {
        manual = true;
        check();
    }

    private void check() {
        if (!running || checking) return;
        checking = true;
        nextCheck = SystemClock.elapsedRealtime() + INTERVAL;
        new Thread(() -> {
            String available = findVersion();
            handler.post(() -> showResult(available));
        }, "ProjetPlusReleaseReminder").start();
    }

    private void showResult(String available) {
        checking = false;
        if (!running || activity.isFinishing() || activity.isDestroyed()) {
            nextCheck = 0;
            return;
        }
        handler.removeCallbacks(timer);
        handler.postDelayed(timer, INTERVAL);
        boolean userRequested = manual;
        manual = false;
        int current;
        try {
            current = versionCode(activity.getPackageManager()
                .getPackageInfo(activity.getPackageName(), 0).versionName);
        } catch (PackageManager.NameNotFoundException ignored) {
            return;
        }
        if (offered < 0) {
            offered = Math.max(current, notifications.getInt(LAST_OFFERED, current));
        }
        int next = versionCode(available);
        if (current < 0) return;
        if (next <= current) {
            if (userRequested) new AlertDialog.Builder(activity)
                .setTitle("Vérifier la mise à jour")
                .setMessage(next < 0 ? "La vérification est indisponible. Réessayez avec une connexion." : "Projet Plus est à jour.")
                .setPositiveButton("Fermer", null).show();
            return;
        }
        if (!userRequested && next <= offered) return;
        if (next > offered) {
            offered = next;
            notifications.edit().putInt(LAST_OFFERED, next).apply();
        }
        new AlertDialog.Builder(activity)
            .setTitle("Mise à jour de Projet Plus")
            .setMessage("Projet Plus " + available + " est disponible.")
            .setNegativeButton("Plus tard", null)
            .setPositiveButton("Ouvrir les téléchargements", (dialog, button) -> {
                try { activity.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(DOWNLOAD))); }
                catch (ActivityNotFoundException ignored) { /* No external browser installed. */ }
            }).show();
    }

    private static int versionCode(String text) {
        if (text == null || !text.matches("[0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}")) return -1;
        String[] parts = text.split("\\.");
        return Integer.parseInt(parts[0]) * 1000000 + Integer.parseInt(parts[1]) * 1000 + Integer.parseInt(parts[2]);
    }

    private static String findVersion() {
        HttpsURLConnection connection = null;
        try {
            connection = (HttpsURLConnection) new URL(API).openConnection();
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(5000);
            connection.setReadTimeout(5000);
            connection.setRequestProperty("User-Agent", "Projet-Plus-Android-update-check");
            connection.setRequestProperty("Accept", "application/vnd.github+json");
            if (connection.getResponseCode() != 200) return null;
            ByteArrayOutputStream body = new ByteArrayOutputStream();
            try (InputStream input = connection.getInputStream()) {
                byte[] buffer = new byte[8192];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    if (body.size() + count > MAX_BYTES) return null;
                    body.write(buffer, 0, count);
                }
            }
            JSONArray releases = new JSONArray(body.toString(StandardCharsets.UTF_8.name()));
            String latest = null;
            for (int i = 0; i < releases.length(); i++) {
                JSONObject release = releases.getJSONObject(i);
                String tag = release.optString("tag_name");
                if (release.optBoolean("draft", true) || !tag.startsWith(PREFIX)) continue;
                String version = tag.substring(PREFIX.length());
                if (versionCode(version) <= versionCode(latest)) continue;
                JSONArray assets = release.optJSONArray("assets");
                if (assets == null) continue;
                for (int j = 0; j < assets.length(); j++) {
                    JSONObject asset = assets.getJSONObject(j);
                    if (asset.optString("name").equals("ProjetPlus-Android.apk")
                        && asset.optString("state").equals("uploaded") && asset.optLong("size") > 0) {
                        latest = version;
                        break;
                    }
                }
            }
            return latest;
        } catch (Exception offlineOrUnavailable) {
            return null;
        } finally {
            if (connection != null) connection.disconnect();
        }
    }
}
