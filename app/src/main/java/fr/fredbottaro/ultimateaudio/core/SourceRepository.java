package fr.fredbottaro.ultimateaudio.core;

import java.util.List;

/** Contract for future FTP/local/WebDAV sources. */
public interface SourceRepository {
    String displayName();
    List<Track> scan() throws Exception;
}
