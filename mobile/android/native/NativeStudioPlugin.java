package it.mtgdeckstudio.app;

import android.content.Intent;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "NativeStudio")
public class NativeStudioPlugin extends Plugin {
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
                getActivity().startActivity(intent);
                call.resolve();
            } catch (Exception ex) { call.reject("Impossibile aprire il server.", ex); }
        });
    }
}
