package fr.fredbottaro.ultimateaudio.core;

/** Contract for future UPnP/DLNA renderer control. */
public interface RendererController {
    void discover();
    void play(Track track) throws Exception;
    void pause() throws Exception;
    void stop() throws Exception;
}
