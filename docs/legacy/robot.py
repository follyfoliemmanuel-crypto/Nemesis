
import os
import shutil
import tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path

CATEGORIES = {
    "Documents PDF": [".pdf"],
    "Images": [".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"],
    "Vidéos": [".mp4", ".avi", ".mkv", ".mov"],
    "Musique": [".mp3", ".wav", ".flac", ".aac"],
    "Bureautique": [".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"],
    "Archives": [".zip", ".rar", ".7z"],
}

def choisir_dossier():
    dossier = filedialog.askdirectory()
    if dossier:
        chemin.set(dossier)
        resultat.config(text="Dossier sélectionné : " + dossier)

def analyser():
    dossier = chemin.get()
    if not dossier or not os.path.isdir(dossier):
        messagebox.showwarning("Attention", "Choisis un dossier valide.")
        return

    apercu.delete("1.0", tk.END)
    total = 0

    for fichier in Path(dossier).iterdir():
        if fichier.is_file():
            categorie = next(
                (nom for nom, extensions in CATEGORIES.items()
                 if fichier.suffix.lower() in extensions),
                "Autres fichiers"
            )
            apercu.insert(tk.END, f"{fichier.name}  →  {categorie}\n")
            total += 1

    resultat.config(text=f"{total} fichier(s) analysé(s). Aucun fichier déplacé.")

def ranger():
    dossier = chemin.get()
    if not dossier or not os.path.isdir(dossier):
        messagebox.showwarning("Attention", "Choisis un dossier valide.")
        return

    if not messagebox.askyesno(
        "Confirmation",
        "Veux-tu vraiment déplacer les fichiers dans leurs catégories ?"
    ):
        return

    deplaces = 0

    for fichier in list(Path(dossier).iterdir()):
        if not fichier.is_file():
            continue

        categorie = next(
            (nom for nom, extensions in CATEGORIES.items()
             if fichier.suffix.lower() in extensions),
            "Autres fichiers"
        )

        destination = Path(dossier) / categorie
        destination.mkdir(exist_ok=True)

        cible = destination / fichier.name
        numero = 1

        while cible.exists():
            cible = destination / f"{fichier.stem}_{numero}{fichier.suffix}"
            numero += 1

        try:
            shutil.move(str(fichier), str(cible))
            deplaces += 1
        except OSError as erreur:
            print(f"Erreur avec {fichier.name}: {erreur}")

    resultat.config(text=f"Terminé : {deplaces} fichier(s) rangé(s).")
    apercu.delete("1.0", tk.END)
    messagebox.showinfo("Terminé", f"{deplaces} fichier(s) rangé(s).")

fenetre = tk.Tk()
fenetre.title("MON ROBOT - Classement automatique")
fenetre.geometry("720x520")
fenetre.minsize(550, 400)
fenetre.configure(bg="#101827")

chemin = tk.StringVar()

tk.Label(
    fenetre, text="MON ROBOT",
    font=("Segoe UI", 24, "bold"),
    fg="white", bg="#101827"
).pack(pady=(20, 5))

tk.Label(
    fenetre, text="Assistant intelligent de rangement de fichiers",
    font=("Segoe UI", 10),
    fg="#aab7ca", bg="#101827"
).pack(pady=(0, 20))

tk.Button(
    fenetre, text="CHOISIR UN DOSSIER",
    command=choisir_dossier,
    bg="#2563eb", fg="white",
    font=("Segoe UI", 11, "bold"),
    relief="flat", padx=15, pady=10
).pack(pady=5)

resultat = tk.Label(
    fenetre, text="Aucun dossier sélectionné",
    fg="#aab7ca", bg="#101827",
    wraplength=650
)
resultat.pack(pady=10)

tk.Button(
    fenetre, text="1. ANALYSER LES FICHIERS",
    command=analyser,
    bg="#334155", fg="white",
    font=("Segoe UI", 10, "bold"),
    relief="flat", padx=12, pady=9
).pack(pady=5)

apercu = tk.Text(
    fenetre, height=13,
    bg="#1e293b", fg="#e2e8f0",
    insertbackground="white",
    font=("Consolas", 9),
    relief="flat"
)
apercu.pack(fill="both", expand=True, padx=20, pady=10)

tk.Button(
    fenetre, text="2. RANGER LES FICHIERS",
    command=ranger,
    bg="#16a34a", fg="white",
    font=("Segoe UI", 11, "bold"),
    relief="flat", padx=15, pady=10
).pack(pady=(0, 15))

fenetre.mainloop()
