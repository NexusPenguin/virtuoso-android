# Audit et assainissement — bases Android 0.875 / Linux 5.11.000

Sources: Android 0.869.1 (correction du routage local), Linux 5.10.075.

## Constats confirmés
- Une IP CA1000T historique (192.168.1.16) restait codée comme défaut dans les deux programmes et leurs anciens outils de stitch.
- L'état de démarrage comportait encore le nom CA1000T et une clé de bibliothèque factice.
- Le backend Android disposait encore d'un endpoint ContentDirectory implicite sur le port 5500 quand aucune bibliothèque UPnP n'était sélectionnée.
- Le code contient encore des traitements historiques spécifiques CA1000T et des éléments du lecteur MPF3 hérité. Ils ne constituent pas tous des routages et n'ont PAS été supprimés sans tests de non-régression.

## Modifications réalisées
- Suppression de l'adresse historique par défaut, y compris outils de stitch.
- Valeurs de départ neutres : aucun serveur ou Renderer prédéfini.
- Interdiction d'inventer l'endpoint ContentDirectory Android en l'absence de sélection.
- Suppression du nom CA1000T de l'état initial et des messages de repli les plus visibles.
- Uniformisation des versions Android 0.875 et Linux 5.11.000.
- Conservation de la logique d'AudioTrack/USB, UPnP et de file de lecture existante.

## Limites et points non validés
- Aucun test réel sur tablette, DAC ou serveur DLNA; la lecture autonome USB ne peut pas être certifiée.
- Une seconde passe de nettoyage architectural serait nécessaire pour retirer chaque branche héritée CA1000T/MPF3 sans casser les fonctionnalités.
- Aucune fusion des deux files de lecture UPnP et USB native; la confirmation de remplacement n'est pas implémentée.
- Les changements de chemin de sélection doivent être validés sur bibliothèques locale et DLNA, puis sur Renderer USB.
- Linux est une nouvelle base de version 5.11.000, et non l'implémentation des paroles.
