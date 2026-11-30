package com.zchord.offline;

import android.os.Bundle;
import android.webkit.WebView;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(AudioRecorderPlugin.class);
        // Allow on-device golden verification over WebView CDP (debug builds only).
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG);
        super.onCreate(savedInstanceState);
    }
}
