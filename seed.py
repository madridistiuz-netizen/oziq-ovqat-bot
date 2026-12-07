# Birlamchi mahsulotlar. Narxlar taxminiy — admin bot orqali o'zgartiradi.
# (nomi, narxi so'mda, o'lchov birligi, emoji[, [(tur nomi, narxi), ...]])

KOKAT_VARIANTS = ["Ukrop", "Kashnich", "Petrushka", "Rayhon", "Yalpiz", "Ko'k piyoz"]

SEED = [
    ("Sabzavotlar", "🥕", [
        ("Kartoshka", 6000, "kg", "🥔"),
        ("Piyoz", 4000, "kg", "🧅"),
        ("Sabzi", 5000, "kg", "🥕"),
        ("Pomidor", 12000, "kg", "🍅"),
        ("Bodring", 10000, "kg", "🥒"),
        ("Karam", 4000, "kg", "🥬"),
        ("Bulg'or qalampiri", 15000, "kg", "🫑"),
        ("Achchiq qalampir", 20000, "kg", "🌶"),
        ("Sarimsoq", 25000, "kg", "🧄"),
        ("Baqlajon", 10000, "kg", "🍆"),
        ("Lavlagi", 5000, "kg", "🟣"),
        ("Ko'katlar", 3000, "bog'", "🌿", [(n, 3000) for n in KOKAT_VARIANTS]),
    ]),
    ("Mevalar", "🍎", [
        ("Olma", 12000, "kg", "🍎"),
        ("Nok", 15000, "kg", "🍐"),
        ("Banan", 22000, "kg", "🍌"),
        ("Apelsin", 20000, "kg", "🍊"),
        ("Mandarin", 18000, "kg", "🍊"),
        ("Limon", 25000, "kg", "🍋"),
        ("Uzum", 20000, "kg", "🍇"),
        ("Anor", 20000, "kg", "🔴"),
        ("Kivi", 30000, "kg", "🥝"),
        ("Xurmo", 15000, "kg", "🟠"),
    ]),
]
