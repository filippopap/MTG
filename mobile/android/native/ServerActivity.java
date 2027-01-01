package it.mtgdeckstudio.app;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.webkit.*;
import android.widget.*;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;
import java.net.URI;
import java.util.Locale;

/** Remote UI is deliberately isolated from Capacitor: no JS interface or native plugins. */
public class ServerActivity extends Activity {
    private WebView web;
    private TextView status;
    private String origin;
    private ValueCallback<Uri[]> chooser;
    private static final int PICK_FILE = 42;

    static String validOrigin(String input) {
        try {
            URI uri = new URI(input);
            if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getHost()==null ||
                uri.getRawUserInfo()!=null || uri.getRawQuery()!=null || uri.getRawFragment()!=null ||
                !(uri.getRawPath().isEmpty() || "/".equals(uri.getRawPath())) ||
                "localhost".equalsIgnoreCase(uri.getHost()) || uri.getPort()>65535 || uri.getPort()==0) return null;
            return "https://" + uri.getHost().toLowerCase(Locale.ROOT) +
                (uri.getPort()==-1 || uri.getPort()==443 ? "" : ":"+uri.getPort());
        } catch (Exception ex) { return null; }
    }

    private boolean sameOrigin(Uri uri) {
        return uri!=null && "https".equalsIgnoreCase(uri.getScheme()) && uri.getUserInfo()==null &&
            origin.equals(validOrigin("https://" + uri.getEncodedAuthority()));
    }
    private void external(Uri uri) {
        if (uri!=null && "https".equalsIgnoreCase(uri.getScheme())) {
            try { startActivity(new Intent(Intent.ACTION_VIEW, uri)); }
            catch (ActivityNotFoundException ex) { status.setText("Nessun browser disponibile."); }
        }
    }
    private void error(String text) { status.setText(text); status.setVisibility(View.VISIBLE); }
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        origin=validOrigin(getIntent().getStringExtra("origin"));
        if(origin==null){finish();return;}
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(Color.rgb(17,26,36));
        ViewCompat.setOnApplyWindowInsetsListener(root,(view,insets)->{
            androidx.core.graphics.Insets bars=insets.getInsets(WindowInsetsCompat.Type.systemBars()|WindowInsetsCompat.Type.displayCutout()|WindowInsetsCompat.Type.ime());
            view.setPadding(bars.left,bars.top,bars.right,bars.bottom);return insets;
        });
        LinearLayout controls=new LinearLayout(this);
        Button home=new Button(this);home.setText("Home");home.setOnClickListener(v->finish());
        Button browser=new Button(this);browser.setText("Browser");browser.setOnClickListener(v->external(Uri.parse(web.getUrl()==null?origin:web.getUrl())));
        Button reload=new Button(this);reload.setText("Ricarica");reload.setOnClickListener(v->new android.app.AlertDialog.Builder(this).setMessage("Ricaricare la pagina? Le modifiche non salvate potrebbero andare perse.").setNegativeButton("Annulla",null).setPositiveButton("Ricarica",(d,w)->{status.setVisibility(View.GONE);web.reload();}).show());
        controls.addView(home);controls.addView(reload);controls.addView(browser);root.addView(controls);
        status=new TextView(this);status.setTextColor(Color.WHITE);status.setPadding(16,12,16,12);status.setVisibility(View.GONE);root.addView(status);
        web=new WebView(this);root.addView(web,new LinearLayout.LayoutParams(-1,0,1));setContentView(root);
        WebSettings settings=web.getSettings();
        settings.setJavaScriptEnabled(true);settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setSupportMultipleWindows(false);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web,false);
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request){
                Uri uri=request.getUrl();
                if(sameOrigin(uri))return false;
                if(request.isForMainFrame() && request.hasGesture())external(uri);
                return true;
            }
            @Override public void onReceivedError(WebView view,WebResourceRequest request,WebResourceError failure){
                if(request.isForMainFrame())error("Server non raggiungibile. Verifica Tailscale oppure torna alla Home per il Life Counter offline.");
            }
            @Override public void onReceivedSslError(WebView view,SslErrorHandler handler,android.net.http.SslError failure){
                handler.cancel();error("Certificato HTTPS non valido. Connessione rifiutata.");
            }
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onShowFileChooser(WebView view,ValueCallback<Uri[]> callback,FileChooserParams config){
                if(chooser!=null)chooser.onReceiveValue(null);
                chooser=callback;
                try {startActivityForResult(config.createIntent(),PICK_FILE);}
                catch(ActivityNotFoundException ex){chooser.onReceiveValue(null);chooser=null;}
                return true;
            }
        });
        web.setDownloadListener((url,agent,disposition,mime,length)->{
            // No session cookies or JavaScript bridge are passed to an external process.
            if(url.startsWith("https://")) external(Uri.parse(url));
            else error("Per scaricare questo file usa la web app nel browser.");
        });
        web.loadUrl(origin+(getIntent().getBooleanExtra("info",false)?"/info":""));
    }
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request==PICK_FILE && chooser!=null){chooser.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result,data));chooser=null;}
    }
    @Override public void onBackPressed(){if(web!=null&&web.canGoBack())web.goBack();else finish();}
    @Override protected void onPause(){CookieManager.getInstance().flush();super.onPause();}
    @Override protected void onDestroy(){
        if(chooser!=null){chooser.onReceiveValue(null);chooser=null;}
        if(web!=null){web.stopLoading();((android.view.ViewGroup)web.getParent()).removeView(web);web.destroy();}
        super.onDestroy();
    }
}
