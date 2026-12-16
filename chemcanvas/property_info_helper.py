# -*- coding: utf-8 -*-
# Property Info & Scientific Method References for ChemCanvas Calculate Dialogs

PROPERTY_INFO_DB = {
    "molecular formula": {
        "title": "Molecular Formula",
        "definition": "The exact count of each chemical element present in a single molecule, ordered according to the Hill system (C first, H second, then remaining elements alphabetically).",
        "reference": "Hill, E. A. (1900). On a System of Indexing Chemical Literature; Adopted by the Classification Division of the U.S. Patent Office. J. Am. Chem. Soc., 22(8), 478-494."
    },
    "formula weight": {
        "title": "Formula Weight (Molecular Weight)",
        "definition": "The sum of the standard atomic weights (weighted by natural isotopic abundance) of all atoms in the molecular formula, expressed in Da or g/mol.",
        "reference": "IUPAC Commission on Isotopic Abundances and Atomic Weights (CIAAW) Standard Atomic Weights."
    },
    "composition": {
        "title": "Elemental Composition (%)",
        "definition": "The mass percentage contributed by each element to the total formula weight of the molecule, used to verify combustion / elemental microanalysis.",
        "reference": "Standard stoichiometric mass-fraction calculation from IUPAC standard atomic weights."
    },
    "molar refractivity": {
        "title": "Molar Refractivity (MR)",
        "definition": "A measure of the total polarizability of a mole of a substance (in cm³/mol), reflecting molecular volume and electronic deformability; widely used in QSAR/QSPR modeling.",
        "reference": "Ghose, A. K., & Crippen, G. M. (1987). Atomic physicochemical parameters for three-dimensional-structure-directed quantitative structure-activity relationships. 2. Modeling dispersive and hydrophobic interactions. J. Chem. Inf. Comput. Sci., 27(1), 21-35."
    },
    "molar volume": {
        "title": "Molar Volume (MV)",
        "definition": "The volume occupied by one mole of the compound in the liquid state at room temperature (in cm³/mol), estimated via additive atomic and ring increments.",
        "reference": "literature group-contribution Additive Atomic & Structural Increment Method (Fedors / Quayle additive group contribution rules)."
    },
    "parachor": {
        "title": "Parachor (P)",
        "definition": "A temperature-independent constant relating molar volume and surface tension (P = MV · γ^(1/4)), used to infer molecular structure and intermolecular cohesion.",
        "reference": "Sugden, S. (1924). A relation between surface tension, density, and chemical composition. J. Chem. Soc., Trans., 125, 1177-1189; Quayle, O. R. (1953). Chem. Rev., 53(3), 439-589."
    },
    "index of refraction": {
        "title": "Index of Refraction (nD)",
        "definition": "The dimensionless ratio of the speed of light in vacuum to its phase velocity in the pure liquid (at 20 °C, sodium D-line), derived from Molar Refractivity and Molar Volume via the Lorentz-Lorenz equation.",
        "reference": "Lorentz, H. A. (1880) & Lorenz, L. (1880). Lorentz-Lorenz equation: (n² - 1)/(n² + 2) = MR / MV."
    },
    "surface tension": {
        "title": "Surface Tension (γ)",
        "definition": "The cohesive energy per unit surface area at a liquid-air interface (in dyne/cm or mN/m), estimated from Parachor and Molar Volume: γ = (P / MV)⁴.",
        "reference": "Sugden, S. (1924). J. Chem. Soc., Trans., 125, 1177-1189; Macleod-Sugden correlation."
    },
    "density": {
        "title": "Density (d)",
        "definition": "The predicted bulk liquid mass per unit volume at 20 °C (in g/cm³), computed as Formula Weight divided by estimated Molar Volume (d = FW / MV).",
        "reference": "Additive Molar Volume group-contribution method (d = FW / MV)."
    },
    "dielectric constant": {
        "title": "Dielectric Constant (Relative Permittivity, εr)",
        "definition": "A measure of a substance's ability to reduce the electrostatic field between charges and store electrical energy relative to vacuum.",
        "reference": "Kirkwood-Onsager / additive polarizability correlation (reported when parameterized for the chemical class)."
    },
    "polarizability": {
        "title": "Mean Molecular Polarizability (α)",
        "definition": "The ease with which the molecule's electron cloud is distorted by an external electric field (in 10⁻²⁴ cm³), proportional to Molar Refractivity: α = (3 / 4πN_A) · MR.",
        "reference": "Clausius-Mossotti / Lorentz-Lorenz relation (Miller, K. J., 1990. J. Am. Chem. Soc., 112(23), 8533-8542)."
    },
    "rdbe": {
        "title": "RDBE (Ring and Double Bond Equivalents)",
        "definition": "Also known as Degree of Unsaturation (DoU) or Index of Hydrogen Deficiency (IHD). Counts the total number of rings plus π-bonds (double bond = 1, triple bond = 2) using: RDBE = C - (H + X)/2 + N/2 + 1.",
        "reference": "McLafferty, F. W., & Tureček, F. (1993). Interpretation of Mass Spectra (4th ed.). University Science Books."
    },
    "monoisotopic mass": {
        "title": "Monoisotopic Mass",
        "definition": "The exact mass (in Da) calculated using the exact mass of the most abundant natural isotope of each element (¹²C = 12.000000, ¹H = 1.007825, ¹⁶O = 15.994915, ¹⁴N = 14.003074). Matches the primary peak in high-resolution mass spectrometry (HRMS).",
        "reference": "IUPAC / AME2020 Atomic Mass Evaluation (Wang, M. et al., 2021. Chinese Physics C, 45(3), 030003)."
    },
    "nominal mass": {
        "title": "Nominal Mass",
        "definition": "The integer mass (in Da) calculated by summing the integer mass numbers (nucleon counts) of the most abundant isotope of each atom in the molecule.",
        "reference": "IUPAC Recommendations for Mass Spectrometry Terms (Murray, K. K. et al., 2013. Pure Appl. Chem., 85(7), 1515-1609)."
    },
    "average mass": {
        "title": "Average Mass",
        "definition": "The molecular mass (in Da) calculated by summing the natural-abundance-weighted average atomic masses of all constituent elements.",
        "reference": "IUPAC Commission on Isotopic Abundances and Atomic Weights (CIAAW)."
    },
    "ms ions": {
        "title": "Mass Spectrometry Ion Peaks (M⁺, M⁻, [M+H]⁺, [M−H]⁻)",
        "definition": "• M⁺ / M⁻: Radical molecular ions formed by loss or gain of 1 electron (m_e = 0.00054858 Da).\n• [M+H]⁺ / [M−H]⁻: Protonated and deprotonated quasimolecular ions formed in positive/negative ESI or APCI mass spectrometry (± 1.007276 Da).",
        "reference": "CODATA Fundamental Physical Constants (electron mass = 0.0005485799 Da; proton mass = 1.0072764666 Da)."
    },
    "clogp": {
        "title": "cLogP (Calculated Octanol–Water Partition Coefficient)",
        "definition": "The base-10 logarithm of a neutral molecule's partition ratio between n-octanol and water (log10(C_octanol / C_water)). Measures lipophilicity vs. hydrophilicity; values ≤ 5 satisfy Lipinski's Rule of Five.",
        "reference": "Wildman, S. A., & Crippen, G. M. (1999). Prediction of Physicochemical Parameters by Atomic Contributions. J. Chem. Inf. Comput. Sci., 39(5), 868-873."
    },
    "tpsa": {
        "title": "TPSA (Topological Polar Surface Area)",
        "definition": "The summed surface area (in Å²) of all polar atoms—primarily oxygen and nitrogen atoms together with their attached hydrogens—used to predict passive membrane transport, oral bioavailability (< 140 Å²), and blood-brain barrier penetration (< 90 Å²).",
        "reference": "Ertl, P., Rohde, B., & Selzer, P. (2000). Fast Calculation of Molecular Polar Surface Area as a Sum of Fragment-Based Contributions and Its Application to the Prediction of Drug Transport Properties. J. Med. Chem., 43(20), 3714-3717."
    },
    "hbd": {
        "title": "HBD / HBA (Hydrogen Bond Donors & Acceptors)",
        "definition": "• HBD: Number of hydrogen-bond donor groups (total O–H and N–H bonds; Lipinski threshold ≤ 5).\n• HBA: Number of hydrogen-bond acceptor atoms (total oxygen and nitrogen atoms; Lipinski threshold ≤ 10).",
        "reference": "Lipinski, C. A., Lombardo, F., Dominy, B. W., & Feeney, P. J. (1997). Experimental and computational approaches to estimate solubility and permeability in drug discovery and development settings. Adv. Drug Deliv. Rev., 23(1-3), 3-25."
    },
    "rotatable bonds": {
        "title": "Rotatable Bonds (nRotB)",
        "definition": "Any single non-ring bond connecting two non-terminal, non-sp hybridized heavy atoms. Measures molecular conformational flexibility; Veber's rule for good oral bioavailability recommends ≤ 10 rotatable bonds.",
        "reference": "Veber, D. F. et al. (2002). Molecular Properties That Influence the Oral Bioavailability of Drug Candidates. J. Med. Chem., 45(12), 2615-2623."
    },
}


def get_property_info_text(dialog_title, result_text):
    """Build a succinct, formatted definition + reference block matching the active Calculate dialog."""
    key_source = f"{dialog_title} {result_text}".lower()

    matched_keys = []
    # Check specific property keywords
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
        if any(tok in key_source for tok in tokens):
            if db_key not in matched_keys:
                matched_keys.append(db_key)

    if not matched_keys:
        # Fallback if opened on an unrecognized label
        return (
            "PROPERTY INFORMATION\n"
            "====================\n\n"
            "No specific reference entry matched this dialog.\n\n"
            "Click 'Back to Result' to return to the calculated property values."
        )

    blocks = []
    for k in matched_keys:
        entry = PROPERTY_INFO_DB[k]
        blocks.append(
            f"{entry['title']}\n"
            f"{'-' * len(entry['title'])}\n"
            f"Definition:\n{entry['definition']}\n\n"
            f"Method / Reference:\n{entry['reference']}"
        )

    return "\n\n========================================\n\n".join(blocks)
