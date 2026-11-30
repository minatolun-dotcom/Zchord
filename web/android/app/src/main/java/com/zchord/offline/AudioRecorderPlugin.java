package com.zchord.offline;

import android.Manifest;
import android.content.Context;
import android.media.MediaRecorder;
import android.util.Base64;

import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;

/**
 * Capacitor plugin "AudioRecorder": native microphone fallback.
 *
 * <p>start() requests RECORD_AUDIO if needed, then records with MediaRecorder
 * into app cache. stop() stops recording, returns the audio as base64 with its
 * MIME type. Rejects with code "PERMISSION_DENIED" when mic permission is denied.
 */
@CapacitorPlugin(
    name = "AudioRecorder",
    permissions = { @Permission(alias = AudioRecorderPlugin.MICROPHONE_ALIAS, strings = { Manifest.permission.RECORD_AUDIO }) }
)
public class AudioRecorderPlugin extends Plugin {

    static final String MICROPHONE_ALIAS = "microphone";

    private static final String PERMISSION_DENIED = "PERMISSION_DENIED";
    private static final String RECORDING_FILE_NAME = "native-recorder-capture.m4a";
    private static final String MIME_TYPE = "audio/mp4";

    private MediaRecorder recorder;
    private File recordingFile;

    @PluginMethod
    public void start(PluginCall call) {
        if (getPermissionState(MICROPHONE_ALIAS) != PermissionState.GRANTED) {
            requestPermissionForAlias(MICROPHONE_ALIAS, call, "startPermissionCallback");
            return;
        }
        startRecording(call);
    }

    @PermissionCallback
    private void startPermissionCallback(PluginCall call) {
        if (getPermissionState(MICROPHONE_ALIAS) != PermissionState.GRANTED) {
            call.reject("Microphone permission denied", PERMISSION_DENIED);
            return;
        }
        startRecording(call);
    }

    @PluginMethod
    public void stop(PluginCall call) {
        MediaRecorder activeRecorder = recorder;
        File outputFile = recordingFile;
        if (activeRecorder == null || outputFile == null) {
            call.reject("No active recording", "NOT_RECORDING");
            return;
        }

        try {
            activeRecorder.stop();
        } catch (IllegalStateException e) {
            activeRecorder.release();
            recorder = null;
            recordingFile = null;
            deleteQuietly(outputFile);
            call.reject("Could not stop recording: " + e.getMessage(), e);
            return;
        }

        activeRecorder.release();
        recorder = null;
        recordingFile = null;

        try {
            byte[] audio = Files.readAllBytes(outputFile.toPath());
            JSObject result = new JSObject();
            result.put("data", Base64.encodeToString(audio, Base64.NO_WRAP));
            result.put("mimeType", MIME_TYPE);
            call.resolve(result);
        } catch (IOException e) {
            call.reject("Could not read recording: " + e.getMessage(), e);
        } finally {
            deleteQuietly(outputFile);
        }
    }

    private void startRecording(PluginCall call) {
        releaseRecorder();

        Context context = getContext();
        File outputFile = new File(context.getCacheDir(), RECORDING_FILE_NAME);
        if (outputFile.exists() && !outputFile.delete()) {
            // Best effort; MediaRecorder overwrites the output file.
        }

        MediaRecorder newRecorder = new MediaRecorder();
        try {
            newRecorder.setAudioSource(MediaRecorder.AudioSource.MIC);
            newRecorder.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            newRecorder.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
            newRecorder.setOutputFile(outputFile.getAbsolutePath());
            newRecorder.prepare();
            newRecorder.start();
        } catch (SecurityException e) {
            newRecorder.release();
            deleteQuietly(outputFile);
            call.reject("Microphone permission denied", PERMISSION_DENIED, e);
            return;
        } catch (IOException | IllegalStateException e) {
            newRecorder.release();
            deleteQuietly(outputFile);
            call.reject("Could not start recording: " + e.getMessage(), e);
            return;
        }

        recorder = newRecorder;
        recordingFile = outputFile;
        call.resolve();
    }

    private void releaseRecorder() {
        if (recorder != null) {
            try {
                recorder.stop();
            } catch (RuntimeException ignored) {
                // Releasing anyway; a never-started recorder cannot stop.
            }
            recorder.release();
            recorder = null;
        }
        recordingFile = null;
    }

    private static void deleteQuietly(File file) {
        if (file != null && file.exists() && !file.delete()) {
            // Best effort cleanup; cache files are not critical.
        }
    }
}
