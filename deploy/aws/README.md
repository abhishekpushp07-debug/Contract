# AWS par Contract website (Mumbai / Hyderabad)

AWS ka Bangalore region nahi hai. Sabse paas: **Mumbai `ap-south-1`** ya **Hyderabad `ap-south-2`**.

## 1. Server banayein (AWS console, ~3 minute)
1. AWS Console → **Lightsail** → Create instance.
2. Region: **Mumbai (ap-south-1)**. Platform: Linux/Unix. Blueprint: **OS Only → Ubuntu 24.04 LTS**.
3. Plan: **2 GB RAM** (lagbhag $12/mahina; build ke liye 2 GB chahiye).
4. Create → instance ke **Networking** tab mein IPv4 firewall par **HTTPS (443)** add karein (HTTP 80 pehle se hota hai).
5. Networking tab mein **static IP** attach karein (free jab tak instance se juda ho).

## 2. Ek command chalayein
Instance page par **Connect using SSH** (browser terminal) kholein, phir:

```bash
curl -fsSL https://raw.githubusercontent.com/abhishekpushp07-debug/Contract/claude/contract-v3-pockets/deploy/aws/setup.sh -o setup.sh
sudo REF=main bash setup.sh
```

Domain ho to pehle uska **A record** static IP par point karein, phir
`sudo DOMAIN=aapka.domain.in REF=main bash setup.sh` chalayein; Caddy apne aap HTTPS lagayega.

Aakhir mein `archive invitations served: 18 (expected 18)` dikhna chahiye.

## Update / rollback
Naya version: `sudo REF=<branch ya commit> bash setup.sh` dobara chalayein.
Purane commit par wapas jaane ke liye wahi command purane commit ke saath.

## Kya deploy hota hai
`main` ka dated archive (18 invitations, 23 lots). Site har card par archive label dikhati hai;
ise live bidding data na samjhein. Koi live collection, schedule ya secret is server par nahi hai.
