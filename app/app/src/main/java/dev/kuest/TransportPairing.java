package dev.kuest;

import android.content.Context;
import android.util.AtomicFile;
import java.io.FileOutputStream;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSocket;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;
import org.json.JSONObject;

/** USB-delivered host certificate pin and random pairing token; never cloud-backed. */
final class TransportPairing {
    final String host, pin, token;
    final int port;

    private TransportPairing(String host, int port, String pin, String token) {
        this.host = host;
        this.port = port;
        this.pin = pin;
        this.token = token;
    }

    static TransportPairing parse(JSONObject o) {
        if (o == null) return null;
        String host = o.optString("host", "");
        int port = o.optInt("port", 0);
        String pin = o.optString("fingerprint", "");
        String token = o.optString("token", "");
        if (host.isEmpty() || host.length() > 255 || port <= 0 || port > 65535
                || !pin.matches("[0-9a-f]{64}") || !token.matches("[A-Za-z0-9_-]{40,128}"))
            return null;
        return new TransportPairing(host, port, pin, token);
    }

    private static AtomicFile file(Context context) {
        return new AtomicFile(new java.io.File(context.getNoBackupFilesDir(), "kuest-pairing.json"));
    }

    static TransportPairing load(Context context) {
        if (context == null) return null;
        try {
            return parse(new JSONObject(new String(file(context).readFully(), StandardCharsets.UTF_8)));
        } catch (Exception ignored) {
            return null;
        }
    }

    void save(Context context) throws IOException {
        AtomicFile f = file(context);
        FileOutputStream out = null;
        try {
            JSONObject o = new JSONObject();
            o.put("host", host);
            o.put("port", port);
            o.put("fingerprint", pin);
            o.put("token", token);
            out = f.startWrite();
            out.write(o.toString().getBytes(StandardCharsets.UTF_8));
            f.finishWrite(out);
        } catch (Exception e) {
            if (out != null) f.failWrite(out);
            throw new IOException("could not save Kuest pairing", e);
        }
    }

    private byte[] pinBytes() {
        byte[] b = new byte[32];
        for (int i = 0; i < b.length; i++)
            b[i] = (byte) Integer.parseInt(pin.substring(i * 2, i * 2 + 2), 16);
        return b;
    }

    Socket connect() throws Exception { return connect(port); }

    Socket connect(int endpointPort) throws Exception {
        final byte[] expected = pinBytes();
        X509TrustManager pinned = new X509TrustManager() {
            @Override public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            @Override public void checkClientTrusted(X509Certificate[] chain, String authType)
                    throws CertificateException {
                throw new CertificateException("client certificate not supported");
            }
            @Override public void checkServerTrusted(X509Certificate[] chain, String authType)
                    throws CertificateException {
                if (chain == null || chain.length == 0)
                    throw new CertificateException("missing Kuest host identity");
                chain[0].checkValidity();
                try {
                    byte[] actual = MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded());
                    if (!MessageDigest.isEqual(actual, expected))
                        throw new CertificateException("Kuest host certificate does not match USB pairing");
                } catch (CertificateException e) {
                    throw e;
                } catch (Exception e) {
                    throw new CertificateException("cannot validate Kuest host identity", e);
                }
            }
        };
        SSLContext tls = SSLContext.getInstance("TLS");
        tls.init(null, new TrustManager[] {pinned}, new SecureRandom());
        Socket raw = new Socket();
        try {
            raw.setTcpNoDelay(true);
            raw.connect(new InetSocketAddress(host, endpointPort), 2500);
            raw.setSoTimeout(3000);
            SSLSocket encrypted = (SSLSocket) tls.getSocketFactory().createSocket(raw, host, endpointPort, true);
            encrypted.setSoTimeout(3000);
            encrypted.startHandshake();
            return encrypted;
        } catch (Exception e) {
            try { raw.close(); } catch (IOException ignored) {}
            throw e;
        }
    }
}
