package com.zchord.offline;

import android.os.Bundle;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(AudioRecorderPlugin.class);
        super.onCreate(savedInstanceState);
    }
}
