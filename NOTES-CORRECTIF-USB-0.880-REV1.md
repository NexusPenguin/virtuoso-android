# Revue USB — correctif d’interface diagnostic basé sur 0.880

## Observations établies dans les sources

- `UsbExclusiveSession` garde une connexion et une interface AudioControl dans des champs statiques (`connection`, `claimedInterface`, `selectedDeviceName`).
- `/api/usb/devices` renvoie `interface_claimed` dès lors que ces champs sont non nuls ; ce n’est pas un test du débit audio ni de la santé de la sortie.
- Le navigateur refuse de commencer un diagnostic sur un DAC dont `device_name` diffère de `selectedDeviceName` si une session est déjà réservée.
- L’API `/api/usb/release` existe déjà, ainsi que `UsbExclusiveSession.release()` ; l’assistant ne l’exposait clairement qu’au terme de son parcours et via `/usb-audio`.
- Le test sonore expérimental est conditionné à une configuration UAC2 PCM32 stéréo ; sa compatibilité universelle et le bit-perfect ne sont pas garantis.

## Modification REV1

Bouton « Libérer la réservation USB » directement dans Diag & Dev, toujours disponible : confirmation, demandes d'arrêt des deux chemins de test, appel de l'API de libération, vérification de l'indicateur de réservation, état rendu visible. Cela n'enlève pas la nécessité d'une éventuelle reconnexion USB sur Android.

## Limites

Ne prétend pas réparer la coupure de son après 15-70 secondes, ni la distorsion Khadas : le problème peut être dans les transferts USB isochrones ou l'horloge/format de flux. Il faut collecter un rapport PCM/UAC propre au Khadas pour une adaptation ciblée. L'API release ne garantit pas de rétablir la sortie Android.

Aucune modification apportée aux sources SAF ni aux bibliothèques. Compilation Android et validation matérielle non effectuées dans cette revue.
