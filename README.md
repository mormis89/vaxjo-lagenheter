# vaxjo-lagenheter

Alla lediga hyreslägenheter i Växjö kommun på ett ställe, från kommunala och privata hyresvärdar och portaler. Uppdateras var tredje timme under dagen med GitHub Actions och publiceras på GitHub Pages. Privat bruk.

## Källor
Vidingehem (Boplats Växjö), K2A, Heimstaden, Brinova, CA Fastigheter, Victoriahem, Sveafastigheter, Nivika, M2 Gruppen, HomeQ, SBS Student, Famera och Rappe Fastigheter. Se `config/kallor.yaml`.

Hyresvärdslistan bygger på SCB:s allmänna företagsregister. Källa: SCB (Statistiska centralbyrån), egen bearbetning.

## Inställningar som behövs en gång
1. **GitHub Pages:** Settings → Pages → Source: **GitHub Actions**.
2. **SCB-nyckel:** Settings → Secrets and variables → Actions → New repository secret, namn `SCB_API_NYCKEL`.

## Utveckling
Se `CLAUDE.md` för filkarta, kommandon och regler.
