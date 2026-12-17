package nl.axelman8.darts;

import android.annotation.SuppressLint;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothSocket;
import android.util.Log;
import android.util.Base64;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.util.zip.GZIPInputStream;
import java.util.zip.GZIPOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.locks.ReentrantLock;

final class BluetoothClient {
    static final UUID SERVICE_UUID = UUID.fromString("7a715e67-0d7a-4f89-b0d7-47a16d455501");
    private static final String CLIENT_TOKEN = "d7c87006c31f4da2a4348eeb05b59c8b";
    private final BluetoothAdapter adapter;
    private final AtomicLong sequence = new AtomicLong();
    private final ScheduledExecutorService watchdog = Executors.newSingleThreadScheduledExecutor();
    private volatile String address;
    private volatile String name = "";
    private final Object connectionLock = new Object();
    private final ReentrantLock requestLock = new ReentrantLock(true);
    private final AtomicLong connectionGeneration = new AtomicLong();
    private volatile BluetoothSocket connecting;
    private volatile BluetoothSocket socket;
    private volatile BufferedReader input;
    private volatile BufferedWriter output;
    private volatile long lastFailure;
    private boolean compressionSupported;

    static final class Result {
        final int status;
        final String body;
        Result(int status, String body) { this.status = status; this.body = body; }
    }

    BluetoothClient() { adapter = BluetoothAdapter.getDefaultAdapter(); }

    boolean isAvailable() { return adapter != null; }
    boolean isEnabled() { return adapter != null && adapter.isEnabled(); }
    boolean isConnected() { BluetoothSocket active = socket; return active != null && active.isConnected(); }

    @SuppressLint("MissingPermission")
    List<BluetoothDevice> pairedDevices() {
        List<BluetoothDevice> devices = new ArrayList<>();
        if (adapter != null) devices.addAll(adapter.getBondedDevices());
        devices.sort(Comparator.comparing(d -> {
            String name = d.getName();
            return name == null ? d.getAddress() : name.toLowerCase();
        }));
        return devices;
    }

    void select(String deviceAddress) {
        closeSocket();
        address = deviceAddress;
        name = deviceAddress;
        try { String label = adapter.getRemoteDevice(deviceAddress).getName(); if (label != null) name = label; }
        catch (Exception ignored) {}
        lastFailure = 0;
    }

    String selectedAddress() { return address; }

    @SuppressLint("MissingPermission")
    String selectedName() {
        return name;
    }

    @SuppressLint("MissingPermission")
    Result request(String method, String path, String body, String knownRevision) throws Exception {
        long generation = connectionGeneration.get();
        // Never queue polling and UI actions behind a failed RFCOMM read.
        // Connection getters and cancellation must not acquire this I/O lock.
        if (!requestLock.tryLock(750, TimeUnit.MILLISECONDS))
            throw new IllegalStateException("Bluetooth is bezig. Probeer opnieuw zodra de verbinding is hersteld.");
        try {
            if (generation != connectionGeneration.get()) throw new IllegalStateException("Bluetooth-verzoek geannuleerd");
            return exchange(method, path, body, knownRevision, generation);
        } finally { requestLock.unlock(); }
    }

    private Result exchange(String method, String path, String body, String knownRevision, long generation) throws Exception {
        if (System.currentTimeMillis() - lastFailure < 2000)
            throw new IllegalStateException("Bluetooth probeert opnieuw te verbinden");
        ensureConnected(generation);
        JSONObject message = new JSONObject()
                .put("id", sequence.incrementAndGet())
                .put("clientToken", CLIENT_TOKEN)
                .put("method", method)
                .put("path", path)
                .put("acceptEncoding", "gzip");
        if (knownRevision != null) message.put("knownRevision", knownRevision);
        if (body != null && !body.isEmpty()) {
            if (compressionSupported && body.length() >= 2048) {
                ByteArrayOutputStream bytes = new ByteArrayOutputStream();
                try (GZIPOutputStream zipped = new GZIPOutputStream(bytes)) {
                    zipped.write(body.getBytes(StandardCharsets.UTF_8));
                }
                message.put("bodyGzip", Base64.encodeToString(bytes.toByteArray(), Base64.NO_WRAP));
            } else message.put("body", new JSONObject(body));
        }
        BufferedWriter currentOutput = output;
        BufferedReader currentInput = input;
        BluetoothSocket active = socket;
        ScheduledFuture<?> timeout = watchdog.schedule(() -> {
            Log.w("180HittersBluetooth", "Bluetooth-verzoek duurde te lang; verbinding wordt hersteld");
            try { if (active != null) active.close(); } catch (Exception ignored) {}
        }, 15, TimeUnit.SECONDS);
        try {
            currentOutput.write(message.toString());
            currentOutput.write('\n');
            currentOutput.flush();
            String line = currentInput.readLine();
            if (line == null) throw new IllegalStateException("Bluetooth-verbinding verbroken");
            JSONObject response = new JSONObject(line);
            if (response.optJSONArray("capabilities") != null)
                compressionSupported = response.getJSONArray("capabilities").toString().contains("\"gzip\"");
            if (response.has("bodyGzip")) {
                byte[] packed = Base64.decode(response.getString("bodyGzip"), Base64.DEFAULT);
                ByteArrayOutputStream plain = new ByteArrayOutputStream();
                try (GZIPInputStream zipped = new GZIPInputStream(new ByteArrayInputStream(packed))) {
                    byte[] buffer = new byte[8192]; int count;
                    while ((count = zipped.read(buffer)) != -1) {
                        if (plain.size() + count > 10000000) throw new IllegalStateException("Antwoord te groot");
                        plain.write(buffer, 0, count);
                    }
                }
                return new Result(response.optInt("status", 502), new String(plain.toByteArray(), StandardCharsets.UTF_8));
            }
            Object responseBody = response.opt("body");
            String encoded = responseBody == null || responseBody == JSONObject.NULL ? "{}" :
                    (responseBody instanceof String ? (String) responseBody : responseBody.toString());
            return new Result(response.optInt("status", 502), encoded);
        } catch (Exception error) {
            if (generation == connectionGeneration.get()) {
                lastFailure = System.currentTimeMillis();
                closeSocket();
            }
            throw error;
        } finally { timeout.cancel(false); }
    }

    @SuppressLint("MissingPermission")
    private void ensureConnected(long generation) throws Exception {
        if (generation != connectionGeneration.get()) throw new IllegalStateException("Bluetooth-verzoek geannuleerd");
        if (isConnected()) return;
        compressionSupported = false;
        if (adapter == null || !adapter.isEnabled()) throw new IllegalStateException("Bluetooth staat uit");
        if (address == null) throw new IllegalStateException("Geen NUC gekozen");
        adapter.cancelDiscovery();
        BluetoothDevice device = adapter.getRemoteDevice(address);
        BluetoothSocket candidate = device.createRfcommSocketToServiceRecord(SERVICE_UUID);
        synchronized (connectionLock) { connecting = candidate; }
        ScheduledFuture<?> connectTimeout = watchdog.schedule(() -> {
            try { candidate.close(); } catch (Exception ignored) {}
        }, 10, TimeUnit.SECONDS);
        try {
            if (generation != connectionGeneration.get()) throw new IllegalStateException("Bluetooth-verzoek geannuleerd");
            candidate.connect();
            BufferedReader reader = new BufferedReader(new InputStreamReader(candidate.getInputStream(), StandardCharsets.UTF_8));
            BufferedWriter writer = new BufferedWriter(new OutputStreamWriter(candidate.getOutputStream(), StandardCharsets.UTF_8));
            synchronized (connectionLock) {
                if (generation != connectionGeneration.get()) throw new IllegalStateException("Bluetooth-verzoek geannuleerd");
                input = reader; output = writer; socket = candidate;
            }
            Log.i("180HittersBluetooth", "Verbonden met " + device.getName());
        } catch (Exception error) {
            try { candidate.close(); } catch (Exception ignored) {}
            if (generation == connectionGeneration.get()) lastFailure = System.currentTimeMillis();
            throw error;
        } finally {
            connectTimeout.cancel(false);
            synchronized (connectionLock) { if (connecting == candidate) connecting = null; }
        }
    }

    void closeSocket() {
        BluetoothSocket current, pending;
        synchronized (connectionLock) {
            connectionGeneration.incrementAndGet();
            current = socket; pending = connecting;
            socket = null; input = null; output = null; connecting = null;
        }
        try { if (current != null) current.close(); } catch (Exception ignored) {}
        try { if (pending != null && pending != current) pending.close(); } catch (Exception ignored) {}
    }

    void retryConnection() { closeSocket(); lastFailure = 0; }

    void shutdown() { closeSocket(); watchdog.shutdownNow(); }
}
