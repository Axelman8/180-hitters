package nl.axelman8.darts;

import java.util.Map;
import java.util.regex.Pattern;

final class JsonRequest {
    private static final Pattern CHARSET = Pattern.compile("(?i)\\bcharset\\s*=");
    static void prepare(Map<String, String> headers) {
        // NanoHTTPD 2.3.1 defaults application/json without a charset to
        // US-ASCII. Browser JSON is UTF-8: losing this triples replacement
        // characters every time a match is read and written again.
        String type = headers.get("content-type");
        if (type != null && "application/json".equalsIgnoreCase(type.split(";", 2)[0].trim()) && !CHARSET.matcher(type).find())
            headers.put("content-type", type + "; charset=UTF-8");
    }
}
