package org.museum.lens;

import com.google.zxing.BarcodeFormat;
import com.google.zxing.common.BitMatrix;
import com.google.zxing.qrcode.QRCodeWriter;
import com.sun.net.httpserver.HttpServer;
import java.io.ByteArrayInputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.HashSet;
import java.util.Set;
import javax.imageio.ImageIO;
import org.json.JSONArray;
import org.json.JSONObject;

/** Run with no arguments for an isolated server or supply a disposable guide URL. */
public class Check {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static void fixture() throws Exception {
        String token = "aB_" + "u-".repeat(20);
        String url = "https://old.example.invalid/f/" + token;
        int width = 512;
        BitMatrix qr = new QRCodeWriter().encode(url, BarcodeFormat.QR_CODE, width, width);
        byte[] pixels = new byte[width * width];
        for (int i = 0; i < pixels.length; i++) pixels[i] = (byte) (qr.get(i % width, i / width) ? 0 : 255);
        String payload = Guide.decode(pixels, width, width);
        expect(url.equals(payload), "Camera QR decoding");
        expect(token.equals(Guide.token(token)) && token.equals(Guide.token("/f/" + token)), "Manual token entry");
        for (String invalid : new String[]{"doc-1-folder_a.pdf", "folder_a", "/e/folder_a", url + "?x=1",
                url + "/file", url.substring(0, url.length() - 1), "file:///f/" + token}) {
            try {
                Guide.token(invalid);
                throw new AssertionError("Invalid code accepted");
            } catch (Guide.Unknown expected) {}
        }
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/qr/resolve", exchange -> {
            boolean match = ("code=" + token).equals(exchange.getRequestURI().getRawQuery());
            byte[] data = new JSONObject().put("folder_id", "folder_a").put("display_name", "Folder A")
                    .put("url", "https://other.example.invalid").toString().getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(match ? 200 : 404, data.length);
            try (var out = exchange.getResponseBody()) { out.write(data); }
        });
        server.start();
        try {
            String base = "http://127.0.0.1:" + server.getAddress().getPort();
            Guide folder = new Guide(base, payload);
            expect(folder.link.equals(base + "/artifact/folder_a") && folder.displayName.equals("Folder A"),
                    "Must open the resolved folder on the configured server");
            try {
                new Guide(base, token.toLowerCase(java.util.Locale.ROOT));
                throw new AssertionError("Expired token accepted");
            } catch (Guide.Unknown expected) {}
        } finally { server.stop(0); }
        System.out.println("PASS native QR decoding, token validation, folder lookup, origin and revocation");
    }

    private static void catalogue(String base, int maxFolders) throws Exception {
        Set<String> tokens = new HashSet<>();
        int offset = 0;
        while (true) {
            JSONObject page = new JSONObject(new String(Guide.request(base + "/api/artifacts?limit=100&offset="
                    + offset), StandardCharsets.UTF_8));
            JSONArray list = page.getJSONArray("items");
            for (int i = 0; i < list.length() && offset + i < maxFolders; i++) {
                // Each folder needs two API requests. Keep within the guide's public rate policy.
                if (offset + i > 0 && (offset + i) % 45 == 0) Thread.sleep(61_000);
                String id = list.getJSONObject(i).getString("folder_id");
                expect(id.matches("[A-Za-z0-9_-]+"), "Invalid folder ID");
                var image = ImageIO.read(new ByteArrayInputStream(Guide.request(base + "/api/folders/" + id + "/qr")));
                int w = image.getWidth(), h = image.getHeight();
                byte[] pixels = new byte[w * h];
                for (int j = 0; j < pixels.length; j++) pixels[j] = (byte) (image.getRGB(j % w, j / w) & 255);
                String raw = Guide.decode(pixels, w, h);
                expect(raw != null && raw.contains("/f/") && tokens.add(Guide.token(raw)), "Invalid or duplicate QR");
                Guide item = new Guide(base, raw);
                expect(id.equals(item.folderId) && item.link.equals(base + "/artifact/" + id), "Wrong match");
                expect(Guide.request(item.link).length > 0, "Missing folder chat");
            }
            offset = tokens.size();
            if (offset >= Math.min(maxFolders, page.getInt("total"))) break;
            expect(list.length() > 0, "Incomplete catalogue");
        }
        expect(offset > 0, "No public folders");
        System.out.println("PASS " + offset + " distinct folder QRs and chat links");
    }

    public static void main(String[] args) throws Exception {
        fixture();
        if (args.length > 0) catalogue(args[0], args.length > 1 ? Integer.parseInt(args[1]) : Integer.MAX_VALUE);
    }
}
