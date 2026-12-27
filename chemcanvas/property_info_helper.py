# -*- coding: utf-8 -*-
# Property Info & Scientific Method References for ChemCanvas Calculate Dialogs

RDKIT_DISCLAIMER = (
    "DISCLAIMER: Predicted physicochemical descriptors (such as cLogP, TPSA, HBD/HBA, rotatable bonds, and molar refractivity) are calculated using the cheminformatics software RDKit (Crippen / rdMolDescriptors) when available; simplified additive estimates are used as a fallback for abbreviated groups or when RDKit is unavailable. Determined values are approximate model predictions that may differ from experimental measurements."
)

ELEMENT_SCOPE_REMARK = (
    "Note: Calculations cover common elements parameterized in the calculator's "
    "table (including organic elements and common metals such as Al, Fe, Mn, Cu, "
    "Zn, Ca, Na, Mg, K); rare or non-common elements (e.g., U and other "
    "actinides/lanthanides) are not considered in property predictions and may "
    "return N/A or incomplete results."
)

UNCERTAIN_OR_ESTIMATED_KEYS = {
    "molar refractivity",
    "molar volume",
    "parachor",
    "index of refraction",
    "surface tension",
    "density",
    "dielectric constant",
    "polarizability",
    "clogp",
    "tpsa",
}

PROPERTY_INFO_DB = {
    "molecular formula": {
        "title": "Molecular Formula",
        "definition": "The exact count of each chemical element present in a single molecule, ordered according to the Hill system (C first, H second, then remaining elements alphabetically).",
        "reference": "Hill, E. A. (1900). On a System of Indexing Chemical Literature; Adopted by the Classification Division of the U.S. Patent Office. J. Am. Chem. Soc., 22(8), 478-494.",
    },
    "formula weight": {
        "title": "Formula Weight (Molecular Weight)",
        "definition": "The sum of the standard atomic weights (weighted by natural isotopic abundance) of all atoms in the molecular formula, expressed in Da or g/mol.",
        "reference": "IUPAC Commission on Isotopic Abundances and Atomic Weights (CIAAW) Standard Atomic Weights.",
    },
    "composition": {
        "title": "Elemental Composition (%)",
        "definition": "The mass percentage contributed by each element to the total formula weight of the molecule, used to verify combustion / elemental microanalysis.",
        "reference": "Standard stoichiometric mass-fraction calculation from IUPAC standard atomic weights.",
    },
    "molar refractivity": {
        "title": "Molar Refractivity (MR)",
        "definition": "A measure of the total polarizability of a mole of a substance (in cm³/mol), reflecting molecular volume and electronic deformability; widely used in QSAR/QSPR modeling.",
        "reference": "Ghose, A. K., & Crippen, G. M. (1987). J. Chem. Inf. Comput. Sci., 27(1), 21-35 (RDKit Crippen.MolMR when available).",
    },
    "molar volume": {
        "title": "Molar Volume (MV)",
        "definition": "The volume occupied by one mole of the compound in the liquid state at room temperature (in cm³/mol), estimated via additive atomic and ring increments.",
        "reference": "Group-contribution additive atomic & structural increment method (Fedors / Quayle rules).",
    },
    "parachor": {
        "title": "Parachor (P)",
        "definition": "A temperature-independent constant relating molar volume and surface tension (P = MV · γ^(1/4)), used to infer molecular structure and intermolecular cohesion.",
        "reference": "Sugden, S. (1924). J. Chem. Soc., Trans., 125, 1177-1189; Quayle, O. R. (1953). Chem. Rev., 53(3), 439-589.",
    },
    "index of refraction": {
        "title": "Index of Refraction (nD)",
        "definition": "The dimensionless ratio of the speed of light in vacuum to its phase velocity in the pure liquid (at 20 °C, sodium D-line), derived from Molar Refractivity and Molar Volume via the Lorentz-Lorenz equation.",
        "reference": "Lorentz, H. A. (1880) & Lorenz, L. (1880). Lorentz-Lorenz equation: (n² - 1)/(n² + 2) = MR / MV.",
    },
    "surface tension": {
        "title": "Surface Tension (γ)",
        "definition": "The cohesive energy per unit surface area at a liquid-air interface (in dyne/cm or mN/m), estimated from Parachor and Molar Volume: γ = (P / MV)⁴.",
        "reference": "Sugden, S. (1924). J. Chem. Soc., Trans., 125, 1177-1189; Macleod-Sugden correlation.",
    },
    "density": {
        "title": "Density (d)",
        "definition": "The predicted bulk liquid mass per unit volume at 20 °C (in g/cm³), computed as Formula Weight divided by estimated Molar Volume (d = FW / MV).",
        "reference": "Additive Molar Volume group-contribution method (d = FW / MV).",
    },
    "dielectric constant": {
        "title": "Dielectric Constant (Relative Permittivity, εr)",
        "definition": "A measure of a substance's ability to reduce the electrostatic field between charges and store electrical energy relative to vacuum.",
        "reference": "Kirkwood-Onsager / additive polarizability correlation (reported when parameterized for the chemical class).",
    },
    "polarizability": {
        "title": "Mean Molecular Polarizability (α)",
        "definition": "The ease with which the molecule's electron cloud is distorted by an external electric field (in 10⁻²⁴ cm³), proportional to Molar Refractivity.",
        "reference": "Clausius-Mossotti / Lorentz-Lorenz relation (Miller, K. J., 1990. J. Am. Chem. Soc., 112(23), 8533-8542).",
    },
    "rdbe": {
        "title": "RDBE (Ring and Double Bond Equivalents)",
        "definition": "Also known as Degree of Unsaturation (DoU) or Index of Hydrogen Deficiency (IHD). Counts rings plus π-bonds for organic structures: RDBE = C - (H + X)/2 + N/2 + 1.",
        "reference": "McLafferty, F. W., & Tureček, F. (1993). Interpretation of Mass Spectra (4th ed.). University Science Books.",
    },
    "monoisotopic mass": {
        "title": "Monoisotopic Mass",
        "definition": "The exact mass (in Da) calculated using the exact mass of the most abundant natural isotope of each element. Matches the primary peak in high-resolution mass spectrometry (HRMS).",
        "reference": "IUPAC / AME2020 Atomic Mass Evaluation (Wang, M. et al., 2021. Chinese Physics C, 45(3), 030003).",
    },
    "nominal mass": {
        "title": "Nominal Mass",
        "definition": "The integer mass (in Da) calculated by summing the integer mass numbers of the most abundant isotope of each atom in the molecule.",
        "reference": "IUPAC Recommendations for Mass Spectrometry Terms (Murray, K. K. et al., 2013. Pure Appl. Chem., 85(7), 1515-1609).",
    },
    "average mass": {
        "title": "Average Mass",
        "definition": "The molecular mass (in Da) calculated by summing the natural-abundance-weighted average atomic masses of all constituent elements.",
        "reference": "IUPAC Commission on Isotopic Abundances and Atomic Weights (CIAAW).",
    },
    "ms ions": {
        "title": "Mass Spectrometry Ion Peaks (M⁺, M⁻, [M+H]⁺, [M−H]⁻)",
        "definition": "• M⁺ / M⁻: Radical molecular ions formed by loss or gain of 1 electron (m_e = 0.00054858 Da).\n• [M+H]⁺ / [M−H]⁻: Protonated and deprotonated quasimolecular ions (± 1.007276 Da).",
        "reference": "CODATA Fundamental Physical Constants.",
    },
    "clogp": {
        "title": "cLogP (Calculated Octanol–Water Partition Coefficient)",
        "definition": (
            "Estimates how strongly a neutral molecule prefers fat/oil-like environments "
            "(lipophilicity) versus water (hydrophilicity) on a log10 scale.\n"
            "• Positive values (e.g., palmitic acid, long-chain fats/oils): more lipophilic / oil-soluble.\n"
            "• Negative values (e.g., sugars, glycerol, small alcohols): more hydrophilic / water-soluble.\n"
            "In medicinal chemistry, values <= 5 are also commonly checked as one drug-likeness guideline."
        ),
        "reference": "Wildman, S. A., & Crippen, G. M. (1999). J. Chem. Inf. Comput. Sci., 39(5), 868-873 (RDKit Crippen.MolLogP).",
    },
    "tpsa": {
        "title": "TPSA (Topological Polar Surface Area)",
        "definition": "The summed surface area (in Å²) of polar atoms (mainly O and N with attached hydrogens), often used alongside logP to gauge water affinity and membrane passage.",
        "reference": "Ertl, P., Rohde, B., & Selzer, P. (2000). J. Med. Chem., 43(20), 3714-3717 (RDKit CalcTPSA).",
    },
    "hbd": {
        "title": "HBD / HBA (Hydrogen Bond Donors & Acceptors)",
        "definition": "• HBD: Groups capable of donating a hydrogen bond (typically O–H and N–H).\n• HBA: Atoms capable of accepting a hydrogen bond (typically O and N).",
        "reference": "Lipinski, C. A. et al. (1997). Adv. Drug Deliv. Rev., 23(1-3), 3-25.",
    },
    "rotatable bonds": {
        "title": "Rotatable Bonds (nRotB)",
        "definition": "Single non-ring bonds connecting two non-terminal, non-sp heavy atoms; reflects conformational flexibility.",
        "reference": "Veber, D. F. et al. (2002). J. Med. Chem., 45(12), 2615-2623.",
    },
}


def get_property_info_text(dialog_title, result_text):
    """Build formatted definition + reference blocks matching the active Calculate dialog."""
    key_source = f"{dialog_title} {result_text}".lower()

    matched_keys = []
    keyword_map = [
        ("rdbe", ["rdbe"]),
        ("molecular formula", ["molecular formula"]),
        ("formula weight", ["formula weight"]),
        ("composition", ["composition"]),
        ("molar refractivity", ["molar refractivity"]),
        ("molar volume", ["molar volume"]),
        ("parachor", ["parachor"]),
        ("index of refraction", ["index of refraction"]),
        ("surface tension", ["surface tension"]),
        ("density", ["density"]),
        ("dielectric constant", ["dielectric constant"]),
        ("polarizability", ["polarizability"]),
        ("monoisotopic mass", ["monoisotopic mass"]),
        ("nominal mass", ["nominal mass"]),
        ("average mass", ["average mass"]),
        ("ms ions", ["[m+h]", "[m-h]", "m+ =", "m- =", "mass spectrum", "exact mass"]),
        ("clogp", ["clogp", "logp"]),
        ("tpsa", ["tpsa", "polar surface"]),
        ("hbd", ["hbd", "hba", "hydrogen bond"]),
        ("rotatable bonds", ["rotatable bond"]),
    ]

    for db_key, tokens in keyword_map:
        if any(tok in key_source for tok in tokens) and db_key not in matched_keys:
            matched_keys.append(db_key)

    if not matched_keys:
        return (
            "PROPERTY INFORMATION\n"
            "====================\n\n"
            "No specific reference entry matched this dialog.\n\n"
            "Click 'Back to Result' to return to the calculated property values."
        )

    combined_remark = f"{RDKIT_DISCLAIMER}\n{ELEMENT_SCOPE_REMARK}"

    multiple_selected = len(matched_keys) > 1
    blocks = []

    for k in matched_keys:
        entry = PROPERTY_INFO_DB[k]
        block = (
            f"{entry['title']}\n"
            f"{'-' * len(entry['title'])}\n"
            f"Definition:\n{entry['definition']}\n\n"
            f"Method / Reference:\n{entry['reference']}"
        )
        if not multiple_selected and k in UNCERTAIN_OR_ESTIMATED_KEYS:
            block += f"\n\n{combined_remark}"
        blocks.append(block)

    body = "\n\n========================================\n\n".join(blocks)
    if multiple_selected and any(k in UNCERTAIN_OR_ESTIMATED_KEYS for k in matched_keys):
        return f"{combined_remark}\n\n========================================\n\n{body}"
    return body
