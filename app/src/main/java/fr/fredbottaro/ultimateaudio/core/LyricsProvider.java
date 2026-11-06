package fr.fredbottaro.ultimateaudio.core;

/** Contract for embedded lyrics and optional .lrc support. */
public interface LyricsProvider {
    String lyricsFor(Track track) throws Exception;
}
