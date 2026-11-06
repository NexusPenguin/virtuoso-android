# 0.844 — USB PCM16 192 kHz et lecture sans atténuation (FLAC)

- Les FLAC sont décodés progressivement vers un fichier PCM temporaire privé, sans retenir la piste entière dans le tas Java.
- Le moteur ISO lit ce fichier par blocs d’environ 4 KiB par URB ; prise en charge de longues pistes sous réserve d’espace disque temporaire disponible.
- Le transport FLAC transmet le PCM16 à 0 dB dans des sous-emplacements 32 bits. **Pas bit-perfect 24 bits** : le décodeur produit encore du PCM16.
- Tonalité de test : niveau de sécurité inchangé. WAV historique : comportement inchangé (-12 dB).
- Le fichier temporaire est effacé à la fin de la lecture. Il faut assez de place dans le cache de l’app (environ 1,38 Go pour 30 min en PCM16 stéréo 192 kHz).
- IMPORTANT : le décodage se termine avant la lecture. Streaming USB par blocs, mais **pas encore décodage et lecture simultanés**.
- Expérimental, matériel 192 kHz non validé. Retour Android à retester.
