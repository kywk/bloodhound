package example.bloodhound.bh01;

import java.util.Map;

@FunctionalInterface
public interface JsonHttpClient {
    Map<String, Object> get(String path);
}
