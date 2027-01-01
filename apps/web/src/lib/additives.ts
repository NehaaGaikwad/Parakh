// Names and technological functions of additive codes that are common on Indian labels.
// Identification only: this says nothing about safety, permitted levels or legal status.
import { REGISTER } from "./additiveNames.ts";

// Shorter, familiar names for common codes. Everything else comes from the register.
const ADDITIVES: Record<string, [string, string]> = {
  E100: ["Curcumin", "Colour"], E101: ["Riboflavin", "Colour"], E102: ["Tartrazine", "Colour"], E110: ["Sunset yellow FCF", "Colour"],
  E122: ["Azorubine", "Colour"], E124: ["Ponceau 4R", "Colour"], E129: ["Allura red", "Colour"], E133: ["Brilliant blue FCF", "Colour"],
  E150A: ["Plain caramel", "Colour"], E150C: ["Ammonia caramel", "Colour"], E150D: ["Sulphite ammonia caramel", "Colour"],
  E160A: ["Carotenes", "Colour"], E160C: ["Paprika extract", "Colour"], E170: ["Calcium carbonate", "Colour / anti-caking agent"],
  E200: ["Sorbic acid", "Preservative"], E202: ["Potassium sorbate", "Preservative"], E211: ["Sodium benzoate", "Preservative"],
  E220: ["Sulphur dioxide", "Preservative"], E223: ["Sodium metabisulphite", "Preservative"], E224: ["Potassium metabisulphite", "Preservative"],
  E260: ["Acetic acid", "Acidity regulator"], E270: ["Lactic acid", "Acidity regulator"], E282: ["Calcium propionate", "Preservative"],
  E296: ["Malic acid", "Acidity regulator"], E300: ["Ascorbic acid", "Antioxidant"], E319: ["TBHQ", "Antioxidant"], E320: ["BHA", "Antioxidant"],
  E321: ["BHT", "Antioxidant"], E322: ["Lecithins", "Emulsifier"], E322I: ["Lecithin", "Emulsifier"], E325: ["Sodium lactate", "Acidity regulator"],
  E327: ["Calcium lactate", "Acidity regulator"], E330: ["Citric acid", "Acidity regulator"], E331: ["Sodium citrates", "Acidity regulator"],
  E334: ["Tartaric acid", "Acidity regulator"], E338: ["Phosphoric acid", "Acidity regulator"], E339: ["Sodium phosphates", "Stabiliser"],
  E340: ["Potassium phosphates", "Stabiliser"], E341: ["Calcium phosphates", "Raising / anti-caking agent"], E407: ["Carrageenan", "Thickener"],
  E410: ["Locust bean gum", "Thickener"], E412: ["Guar gum", "Thickener"], E414: ["Gum arabic", "Thickener"], E415: ["Xanthan gum", "Thickener"],
  E420: ["Sorbitol", "Humectant / sweetener"], E422: ["Glycerol", "Humectant"], E440: ["Pectins", "Gelling agent"],
  E450: ["Diphosphates", "Raising agent"], E451: ["Triphosphates", "Humectant"], E452: ["Polyphosphates", "Stabiliser"],
  E460: ["Cellulose", "Bulking agent"], E466: ["Carboxymethyl cellulose", "Thickener"], E471: ["Mono- and diglycerides of fatty acids", "Emulsifier"],
  E472E: ["DATEM", "Emulsifier"], E476: ["Polyglycerol polyricinoleate", "Emulsifier"], E481: ["Sodium stearoyl lactylate", "Emulsifier"],
  E492: ["Sorbitan tristearate", "Emulsifier"], E500: ["Sodium carbonates", "Raising agent"], E500II: ["Sodium bicarbonate", "Raising agent"],
  E501: ["Potassium carbonates", "Acidity regulator"], E503: ["Ammonium carbonates", "Raising agent"], E503II: ["Ammonium bicarbonate", "Raising agent"],
  E508: ["Potassium chloride", "Thickener"], E516: ["Calcium sulphate", "Firming agent"], E551: ["Silicon dioxide", "Anti-caking agent"],
  E621: ["Monosodium glutamate", "Flavour enhancer"], E627: ["Disodium guanylate", "Flavour enhancer"], E631: ["Disodium inosinate", "Flavour enhancer"],
  E635: ["Disodium ribonucleotides", "Flavour enhancer"], E950: ["Acesulfame K", "Sweetener"], E951: ["Aspartame", "Sweetener"],
  E955: ["Sucralose", "Sweetener"], E960: ["Steviol glycosides", "Sweetener"], E965: ["Maltitol", "Sweetener"], E1422: ["Acetylated distarch adipate", "Thickener"],
  E1442: ["Hydroxypropyl distarch phosphate", "Thickener"],
};

export const describeAdditive = (code: string) => {
  const key = code.toUpperCase().replace(/^INS/, "E").replace(/[^A-Z0-9]/g, "");
  const subtype = key.replace(/[IVX]+$/, "");
  // Most specific first; a sub-type or variant without its own entry takes its parent's name.
  const candidates = [key, subtype, subtype.replace(/[A-H]$/, "")];
  const found = candidates.map((item) => ADDITIVES[item] ?? REGISTER[item]).find(Boolean);
  const role = found?.[1] || candidates.map((item) => REGISTER[item]?.[1]).find(Boolean) || null;
  return { code: key.replace(/^(E\d{3,4}[A-H]?)([IVX]+)$/, (_, base: string, part: string) => `${base}(${part.toLowerCase()})`), name: found?.[0] ?? "Food additive", role };
};
