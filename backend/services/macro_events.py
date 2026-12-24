"""
Curated catalogue of macroeconomic episodes used to annotate statistical shocks.

Matching is by (year, country, region). An event may be global, regional/multi-country, or
country-specific; annotations are returned most-specific first. This is interpretive context,
not causal attribution: a Z-score flag and a catalogue match co-occur, nothing more.
"""
from __future__ import annotations

from dataclasses import dataclass

LAC = "Latin America & Caribbean"
MENA = "Middle East & North Africa"


@dataclass(frozen=True)
class MacroEvent:
    id: str
    name: str
    start_year: int
    end_year: int
    scope: str  # "global" | "regional" | "country"
    description: str
    regions: tuple[str, ...] = ()
    countries: tuple[str, ...] = ()

    def covers(self, year: int, country_code: str, region: str | None) -> bool:
        if not (self.start_year <= year <= self.end_year):
            return False
        if self.scope == "global":
            return True
        return country_code in self.countries or (region is not None and region in self.regions)


_SOVIET_BLOC = (
    "RUS", "UKR", "BLR", "KAZ", "GEO", "ARM", "AZE", "MDA", "KGZ", "TJK", "TKM", "UZB",
    "LTU", "LVA", "EST", "POL", "HUN", "CZE", "SVK", "BGR", "ROU", "ALB", "SVN", "HRV",
    "MKD", "SRB", "BIH", "MNE", "MNG",
)

EVENTS: tuple[MacroEvent, ...] = (
    # ---- country-specific
    MacroEvent("venezuela_collapse", "Venezuelan Economic Collapse", 2014, 2021, "country",
               "Oil-price collapse, hyperinflation and sanctions cut Venezuelan output by roughly three quarters.",
               countries=("VEN",)),
    MacroEvent("zimbabwe_hyperinflation", "Zimbabwe Hyperinflation", 2007, 2009, "country",
               "Hyperinflation and land-reform disruption collapsed output before dollarisation.",
               countries=("ZWE",)),
    MacroEvent("syria_civil_war", "Syrian Civil War", 2011, 2016, "country",
               "Armed conflict destroyed productive capacity and trade.", countries=("SYR",)),
    MacroEvent("libya_civil_war", "Libyan Civil War", 2011, 2012, "country",
               "Conflict halted oil output in 2011, followed by a sharp rebound in 2012.", countries=("LBY",)),
    MacroEvent("ukraine_war", "Russia-Ukraine War & Energy Shock", 2022, 2023, "country",
               "Invasion, sanctions and energy-market disruption.", countries=("UKR", "RUS", "BLR", "MDA")),
    MacroEvent("argentina_2001", "Argentine Economic Crisis", 2001, 2003, "country",
               "Convertibility collapse, sovereign default and deep recession followed by rebound.",
               countries=("ARG",)),
    MacroEvent("russia_1998", "Russian Financial Crisis", 1998, 1999, "country",
               "Ruble devaluation and sovereign default.", countries=("RUS",)),
    MacroEvent("tequila_1994", "Mexican Peso (Tequila) Crisis", 1994, 1995, "country",
               "Peso devaluation and banking crisis.", countries=("MEX", "ARG")),
    MacroEvent("iraq_war_2003", "Iraq War", 2003, 2004, "country",
               "Invasion and post-war reconstruction swings.", countries=("IRQ",)),
    MacroEvent("rwanda_1994", "Rwandan Genocide", 1994, 1995, "country",
               "Mass violence and state collapse, followed by reconstruction.", countries=("RWA",)),
    # ---- multi-country / regional
    MacroEvent("gulf_war_1991", "Gulf War", 1990, 1991, "regional",
               "Invasion of Kuwait, oil-price spike and regional disruption.",
               countries=("KWT", "IRQ", "SAU", "JOR", "ISR", "YEM", "EGY")),
    MacroEvent("soviet_transition", "Dissolution of the USSR / Transition Recession", 1990, 1996, "regional",
               "Collapse of central planning and trade blocs triggered deep transition recessions.",
               countries=_SOVIET_BLOC),
    MacroEvent("lac_debt_1982", "Latin American Debt Crisis", 1982, 1983, "regional",
               "Sovereign debt defaults after the US rate surge.", regions=(LAC,)),
    MacroEvent("asian_crisis_1997", "Asian Financial Crisis", 1997, 1999, "regional",
               "Currency collapses and capital flight across East and Southeast Asia.",
               countries=("THA", "IDN", "KOR", "MYS", "PHL", "HKG")),
    MacroEvent("dotcom_2001", "Dot-com Bust", 2001, 2002, "regional",
               "Technology-equity collapse and global manufacturing slowdown.",
               countries=("USA", "CAN", "GBR", "DEU", "FRA", "JPN", "SWE", "FIN")),
    MacroEvent("eurozone_crisis", "Eurozone Sovereign Debt Crisis", 2010, 2013, "regional",
               "Sovereign stress and austerity in the euro periphery.",
               countries=("GRC", "PRT", "IRL", "ESP", "ITA", "CYP")),
    MacroEvent("arab_spring", "Arab Spring", 2011, 2012, "regional",
               "Political upheaval and disrupted output across MENA.", regions=(MENA,)),
    MacroEvent("commodity_bust_2014", "Commodity Price Collapse", 2014, 2016, "regional",
               "Oil and metals prices fell sharply, hitting commodity exporters.",
               countries=("RUS", "BRA", "NGA", "SAU", "AGO", "KAZ", "COL", "NOR", "CAN", "AZE", "IRQ", "DZA", "ZAF")),
    # ---- global
    MacroEvent("oil_crisis_1973", "1973 Oil Crisis & Stagflation", 1973, 1975, "global",
               "OPEC embargo quadrupled oil prices and triggered global stagflation."),
    MacroEvent("oil_shock_1979", "Second Oil Shock & Volcker Disinflation", 1979, 1982, "global",
               "Iranian revolution oil shock and aggressive monetary tightening produced a global recession."),
    MacroEvent("gfc_2008", "Global Financial Crisis", 2008, 2010, "global",
               "US housing and banking collapse triggered the deepest post-war downturn, followed by a 2010 rebound."),
    MacroEvent("covid_2020", "COVID-19 Pandemic Shock", 2020, 2021, "global",
               "Lockdowns caused the sharpest synchronous contraction in decades (2020), then a rebound (2021)."),
)

_SCOPE_ORDER = {"country": 0, "regional": 1, "global": 2}


def events_for(country_code: str, region: str | None, year: int) -> list[MacroEvent]:
    matches = [e for e in EVENTS if e.covers(year, country_code, region)]
    return sorted(matches, key=lambda e: (_SCOPE_ORDER[e.scope], e.start_year))


def context_label(events: list[MacroEvent]) -> str:
    return events[0].name if events else "Idiosyncratic / unattributed shock"
