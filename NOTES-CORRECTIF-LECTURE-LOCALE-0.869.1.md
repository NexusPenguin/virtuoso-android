# Virtuoso Android 0.869.1 — correctif de routage local

Base : 0.869 bandeau titre seul. Aucun changement volontaire du moteur audio USB, de la file de lecture, ni de la gestion distante Linux→Android.

- Après effacement des données : destination audio initiale = Lecteur Android, plus Renderer UPnP.
- Suppression du repli implicite de AVTransport vers une adresse CA1000T lorsque aucun Renderer UPnP explicite n’est configuré.
- Le menu Destination audio propose toujours « Lecteur Android » même si la découverte UPnP est indisponible (attente réseau limitée à 2,5 secondes dans ce menu).
- Les préférences utilisateur de destination explicite restent conservées.

Tests requis sur tablette : bibliothèque locale et DLNA en lecture autonome ; sélecteur accessible en erreur réseau ; contrôle Linux→Renderer USB natif sans régression.

Limite : l’absence totale de gel de l’interface ne peut pas être démontrée sans exécution sur Android ; les autres chemins bloquants éventuels ne sont pas encore éliminés.
