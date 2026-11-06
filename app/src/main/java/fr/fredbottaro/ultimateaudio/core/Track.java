package fr.fredbottaro.ultimateaudio.core;

/** Immutable metadata model. Network/local sources will populate this later. */
public final class Track {
    public final String title;
    public final String artist;
    public final String album;
    public final String uri;
    public final String embeddedLyrics;

    public Track(String title, String artist, String album, String uri, String embeddedLyrics) {
        this.title = title;
        this.artist = artist;
        this.album = album;
        this.uri = uri;
        this.embeddedLyrics = embeddedLyrics;
    }
}
