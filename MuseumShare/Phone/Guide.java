package org.museum.lens;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.io.*;
import java.net.*;
import java.util.regex.Pattern;
import org.json.JSONObject;

final class Guide {
    private static final Pattern TOKEN = Pattern.compile("[A-Za-z0-9_-]{43}");
    static String decode(byte[] pixels,int width,int height) {
        LuminanceSource src=new PlanarYUVLuminanceSource(pixels,width,height,0,0,width,height,false);
        try { return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(src))).getText(); }
        catch (ReaderException e) { return null; }
    }

    static final class Unknown extends IOException {
        private static final long serialVersionUID = 1;
    }

    // Read the token only. A printed address may belong to an older network.
    static String token(String raw) throws Unknown {
        String value = raw.trim();
        if (TOKEN.matcher(value).matches()) return value;
        try {
            URI uri = new URI(value);
            String path = uri.getRawPath();
            if (uri.isAbsolute() && (!("http".equalsIgnoreCase(uri.getScheme())
                    || "https".equalsIgnoreCase(uri.getScheme())) || uri.getHost() == null)) throw new Unknown();
            if (uri.getRawQuery() != null || uri.getRawFragment() != null || uri.getUserInfo() != null
                    || path == null || !path.startsWith("/f/")) throw new Unknown();
            String token = path.substring(3);
            if (TOKEN.matcher(token).matches()) return token;
        } catch (URISyntaxException ignored) {}
        throw new Unknown();
    }

    static void download(String url, OutputStream out) throws IOException {
        HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();
        c.setInstanceFollowRedirects(false);
        c.setUseCaches(false);
        c.setConnectTimeout(5000);
        c.setReadTimeout(10000);
        try {
            int status=c.getResponseCode();
            if(status==404 || status==422 || status==400) throw new Unknown();
            if(status!=200) throw new IOException("HTTP "+status);
            try(InputStream in=c.getInputStream()){
                byte[] buf=new byte[16384];
                for(int n;(n=in.read(buf))!=-1;){
                    out.write(buf,0,n);
                }
            }
        } finally { c.disconnect(); }
    }

    static byte[] request(String url) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        download(url, out);
        return out.toByteArray();
    }

    final String displayName, folderId, link;
    Guide(String base, String payload) throws Exception {
        byte[] data = request(base + "/api/qr/resolve?code=" + token(payload));
        JSONObject folder = new JSONObject(new String(data, "UTF-8"));
        folderId = folder.getString("folder_id");
        if (!folderId.matches("[A-Za-z0-9_-]+")) throw new Unknown();
        displayName = folder.getString("display_name");
        // The server-rendered WebView handles optional pictures and folder citations.
        link = base + "/artifact/" + folderId;
    }
}
