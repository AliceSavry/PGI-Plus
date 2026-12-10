package fr.solutionplus.client;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.net.URI;
import java.net.URISyntaxException;
import java.util.Locale;

public final class MainActivity extends Activity {
    private static final String PREFERENCES = "solution-plus-client";
    private static final String ADDRESS = "adresse-serveur";
    private static final String SESSION = "android.support.customtabs.extra.SESSION";
    private static final String TOOLBAR_COLOR = "android.support.customtabs.extra.TOOLBAR_COLOR";
    private static final int PLUM = 0xff503e84;
    private static final int INK = 0xff272438;
    private static final int FIELD = 0xfff4f0ff;
    private EditText address;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        final ScrollView page = new ScrollView(this);
        page.setFillViewport(true);
        page.setBackgroundColor(0xfffaf8ff);
        final LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setGravity(Gravity.CENTER_HORIZONTAL | Gravity.CENTER_VERTICAL);
        final int horizontal = dp(24), vertical = dp(32);
        column.setPadding(horizontal, vertical, horizontal, vertical);
        column.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                final Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                view.setPadding(horizontal + bars.left, vertical + bars.top, horizontal + bars.right, vertical + bars.bottom);
            }
            return insets;
        });
        page.addView(column, new ScrollView.LayoutParams(-1, -2));
        final LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(20), dp(24), dp(20), dp(24));
        panel.setBackground(rounded(Color.WHITE, 20, 0xffe6def9));
        final int screenWidth = getResources().getDisplayMetrics().widthPixels;
        final int width = Math.min(dp(520), Math.max(dp(240), screenWidth - 2*horizontal));
        column.addView(panel, new LinearLayout.LayoutParams(width, -2));

        final TextView label = text("SOLUTION PLUS • V2", 12, PLUM);
        label.setTypeface(null, Typeface.BOLD);
        panel.addView(label);
        final TextView title = text("Ouvrir mon espace", 28, INK);
        title.setTypeface(null, Typeface.BOLD);
        if (Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
        add(panel, title, 8);
        add(panel, text("Connectez-vous au serveur Solution Plus. Vos dossiers restent sur l’ordinateur qui héberge le serveur.", 16, INK), 12);

        final TextView fieldLabel = text("Adresse HTTPS du serveur", 14, INK);
        fieldLabel.setTypeface(null, Typeface.BOLD);
        add(panel, fieldLabel, 24);
        address = new EditText(this);
        address.setId(View.generateViewId());
        fieldLabel.setLabelFor(address.getId());
        address.setHint("https://solution.exemple.fr");
        address.setSingleLine(true);
        address.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        address.setBackground(rounded(FIELD, 10, 0xffd9ceee));
        address.setMinHeight(dp(52));
        address.setPadding(dp(12), 0, dp(12), 0);
        address.setTextColor(INK);
        address.setText(prefs().getString(ADDRESS, ""));
        add(panel, address, 6);
        address.setOnEditorActionListener((v, action, event) -> {
            if (action == android.view.inputmethod.EditorInfo.IME_ACTION_GO) {
                open(); return true;
            }
            return false;
        });
        address.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_GO);

        final Button button = new Button(this);
        button.setText("Ouvrir Solution Plus");
        button.setAllCaps(false);
        button.setTextColor(Color.WHITE);
        button.setTypeface(null, Typeface.BOLD);
        button.setBackground(rounded(PLUM, 12, PLUM));
        button.setMinHeight(dp(52));
        button.setOnClickListener(v -> open());
        add(panel, button, 20);
        add(panel, text("Le serveur doit être en marche et accessible via un réseau de confiance ou un VPN. N’ignorez jamais un avertissement de certificat du navigateur.", 13, 0xff504968), 16);

        setContentView(page);
        column.setFocusableInTouchMode(true);
        column.requestFocus();
    }

    private SharedPreferences prefs() {
        return getSharedPreferences(PREFERENCES, MODE_PRIVATE);
    }

    private void open() {
        final String normalized;
        try {
            normalized = normalizedAddress(address.getText().toString());
        } catch (IllegalArgumentException ex) {
            address.setError("Saisissez une adresse HTTPS de serveur, sans identifiant, chemin ni paramètres.");
            address.requestFocus();
            return;
        }
        address.setError(null);
        prefs().edit().putString(ADDRESS, normalized).apply();
        address.setText(normalized);
        final Intent intent = webIntent(Uri.parse(normalized));
        // Le navigateur garde son isolation et gère PDF, téléchargement et sélecteur de fichiers.
        Bundle session = new Bundle();
        session.putBinder(SESSION, null);
        intent.putExtras(session);
        intent.putExtra(TOOLBAR_COLOR, PLUM);
        try {
            startActivity(intent);
        } catch (ActivityNotFoundException ex) {
            new android.app.AlertDialog.Builder(this).setTitle("Navigateur introuvable")
                .setMessage("Installez un navigateur compatible HTTPS pour ouvrir Solution Plus.")
                .setPositiveButton("Fermer", null).show();
        }
    }

    private static Intent webIntent(Uri uri) {
        return new Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE);
    }

    static String normalizedAddress(String input) {
        try {
            URI uri = new URI(input.trim());
            if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getRawUserInfo() != null
                || uri.getHost() == null || uri.getHost().isEmpty() || uri.getRawQuery() != null
                || uri.getRawFragment() != null || uri.getPort() < -1 || uri.getPort() == 0
                || uri.getPort() > 65535 || !(uri.getRawPath().isEmpty() || "/".equals(uri.getRawPath()))) {
                throw new IllegalArgumentException("Invalid address");
            }
            final String host = uri.getHost().toLowerCase(Locale.ROOT);
            if ("localhost".equals(host) || host.startsWith("127.") || "[::1]".equals(host))
                throw new IllegalArgumentException("Localhost is this device, not the host");
            return new URI("https", null, host, uri.getPort() == 443 ? -1 : uri.getPort(), "/", null, null).toASCIIString();
        } catch (URISyntaxException ex) {
            throw new IllegalArgumentException("Invalid address", ex);
        }
    }

    private TextView text(String value, int sp, int color) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextSize(sp);
        view.setTextColor(color);
        return view;
    }

    private void add(LinearLayout parent, View child, int top) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(top);
        parent.addView(child, params);
    }

    private GradientDrawable rounded(int fill, int radius, int stroke) {
        GradientDrawable background = new GradientDrawable();
        background.setColor(fill);
        background.setCornerRadius(dp(radius));
        background.setStroke(dp(1), stroke);
        return background;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
