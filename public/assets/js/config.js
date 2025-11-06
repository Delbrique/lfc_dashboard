// Mapping des images (chemins absolus car Flask sert /data/*)
const IMG_MAP = {
  global: {
    repartition: "/data/01_repartition_resultats.png",
    homeaway:    "/data/02_domicile_exterieur_buts.png",
    adv:         "/data/03_adv_attack_defense.png",
    timeseries:  "/data/04_timeseries_buts_marques.png"
  },
  home: {
    repartition: "/data/01_repartition_resultats_domicile.png",
    homeaway:    "/data/02_domicile_exterieur_buts_domicile.png",
    adv:         "/data/03_adv_attack_defense_domicile.png",
    timeseries:  "/data/04_timeseries_buts_marques_domicile.png"
  },
  away: {
    repartition: "/data/01_repartition_resultats_exterieur.png",
    homeaway:    "/data/02_domicile_exterieur_buts_exterieur.png",
    adv:         "/data/03_adv_attack_defense_exterieur.png",
    timeseries:  "/data/04_timeseries_buts_marques_exterieur.png"
  }
};
