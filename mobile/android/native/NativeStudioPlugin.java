package it.mtgdeckstudio.app;

import android.content.Intent;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "NativeStudio")
public class NativeStudioPlugin extends Plugin {
    @PluginMethod
    public void checkUpdate(PluginCall call) {
        String origin=ServerActivity.validOrigin(call.getString("url",""));
        if(origin==null){call.reject("Indirizzo HTTPS non valido.");return;}
        new Thread(() -> {
            javax.net.ssl.HttpsURLConnection connection=null;
            try {
                connection=(javax.net.ssl.HttpsURLConnection)new java.net.URL(origin+"/api/android/latest").openConnection();
                connection.setConnectTimeout(6000);connection.setReadTimeout(6000);
                connection.setInstanceFollowRedirects(false);connection.setUseCaches(false);
                if(connection.getResponseCode()!=200)throw new java.io.IOException("Risposta non disponibile");
                java.io.ByteArrayOutputStream body=new java.io.ByteArrayOutputStream();
                try(java.io.InputStream input=connection.getInputStream()){
                    byte[] buffer=new byte[2048];int count;
                    while((count=input.read(buffer))!=-1){if(body.size()+count>16384)throw new java.io.IOException("Risposta troppo grande");body.write(buffer,0,count);}
                }
                org.json.JSONObject manifest=new org.json.JSONObject(body.toString("UTF-8"));
                android.content.pm.PackageManager pm=getContext().getPackageManager();
                android.content.pm.PackageInfo info=pm.getPackageInfo(getContext().getPackageName(),android.content.pm.PackageManager.GET_SIGNATURES);
                long installed=android.os.Build.VERSION.SDK_INT>=28?info.getLongVersionCode():info.versionCode;
                com.getcapacitor.JSObject result=new com.getcapacitor.JSObject();
                result.put("installedVersion",info.versionName);
                result.put("available",manifest.optBoolean("available",false));result.put("updateAvailable",false);result.put("signatureMatches",false);
                if(manifest.optBoolean("available",false)){
                    String sha=manifest.getString("sha256"), cert=manifest.getString("certSha256"), version=manifest.getString("version");
                    long code=manifest.getLong("versionCode");
                    if(!getContext().getPackageName().equals(manifest.getString("appId"))||!sha.matches("[a-f0-9]{64}")||!cert.matches("[a-f0-9]{64}")||!version.matches("[0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}")||code<=0)throw new java.io.IOException("Release non valida");
                    boolean matches=false;
                    if(info.signatures!=null&&info.signatures.length==1){
                        byte[] digest=java.security.MessageDigest.getInstance("SHA-256").digest(info.signatures[0].toByteArray());
                        StringBuilder hex=new StringBuilder();for(byte b:digest)hex.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
                        matches=hex.toString().equals(cert);
                    }
                    result.put("version",version);result.put("sha256",sha);result.put("appId",manifest.getString("appId"));
                    result.put("versionCode",code);result.put("signatureMatches",matches);
                    result.put("updateAvailable",code>installed);
                }
                call.resolve(result);
            } catch(Exception ex){call.reject("Controllo aggiornamenti non disponibile.");}
            finally{if(connection!=null)connection.disconnect();}
        },"mtg-android-update").start();
    }
    @PluginMethod
    public void openUpdate(PluginCall call) {
        String origin=ServerActivity.validOrigin(call.getString("url","")),sha=call.getString("sha256","");
        if(origin==null||!sha.matches("[a-f0-9]{64}")){call.reject("Download non valido.");return;}
        getActivity().runOnUiThread(() -> {
            try {
                getActivity().startActivity(new Intent(Intent.ACTION_VIEW,android.net.Uri.parse(origin+"/api/android/download/"+sha)));
                call.resolve();
            }catch(Exception ex){call.reject("Impossibile aprire il download.");}
        });
    }
    @PluginMethod
    public void keepAwake(PluginCall call) {
        boolean enabled=Boolean.TRUE.equals(call.getBoolean("enabled",false));
        getActivity().runOnUiThread(() -> {
            if(enabled) getActivity().getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else getActivity().getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            call.resolve();
        });
    }
    @PluginMethod
    public void feedback(PluginCall call) {
        boolean longer=Boolean.TRUE.equals(call.getBoolean("long",false));
        getActivity().runOnUiThread(() -> {
            getActivity().getWindow().getDecorView().performHapticFeedback(longer ?
                android.view.HapticFeedbackConstants.LONG_PRESS : android.view.HapticFeedbackConstants.CLOCK_TICK);
            call.resolve();
        });
    }
    @PluginMethod
    public void openServer(PluginCall call) {
        String origin = ServerActivity.validOrigin(call.getString("url", ""));
        if (origin == null) { call.reject("Indirizzo HTTPS non valido."); return; }
        getActivity().runOnUiThread(() -> {
            try {
                Intent intent = new Intent(getActivity(), ServerActivity.class);
                intent.putExtra("origin", origin);
                intent.putExtra("info","info".equals(call.getString("section","")));
                getActivity().startActivity(intent);
                call.resolve();
            } catch (Exception ex) { call.reject("Impossibile aprire il server.", ex); }
        });
    }
}
