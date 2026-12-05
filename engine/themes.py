"""
Themes and visual design tokens for Proposal Cover Pages.
"""
from dataclasses import dataclass
from typing import Tuple

@dataclass
class ThemeColors:
    name: str
    primary: str          # Deep primary brand color (hex)
    secondary: str        # Accent / secondary vibrant color (hex)
    accent: str           # Highlight color (hex)
    dark_bg: str          # Dark card / banner color (hex)
    light_bg: str         # Subtle background tint (hex)
    text_dark: str        # Heading & body text (hex)
    text_muted: str       # Secondary text (hex)
    border: str           # Accent borders (hex)
    tint: str = "#EAF1FB" # Light accent tint for highlights/fills

    def hex_to_rgb(self, hex_code: str) -> Tuple[float, float, float]:
        """Convert #RRGGBB to (r, g, b) normalized to 0.0 - 1.0 for ReportLab"""
        hex_clean = hex_code.lstrip('#')
        return tuple(int(hex_clean[i:i+2], 16) / 255.0 for i in (0, 2, 4))

    def hex_to_rgb_255(self, hex_code: str) -> Tuple[int, int, int]:
        """Convert #RRGGBB to (r, g, b) in 0 - 255 for python-docx"""
        hex_clean = hex_code.lstrip('#')
        return tuple(int(hex_clean[i:i+2], 16) for i in (0, 2, 4))

THEMES = {
    "Voltra Classic": ThemeColors(
        name="Voltra Classic",
        primary="#0F4761",      # Deep teal / navy heading color from reference
        secondary="#156082",    # Accent 1 from reference theme
        accent="#FFD000",       # Yellow highlight for unverified values / to be confirmed
        dark_bg="#0E2841",      # Dark text 2 / banner from reference theme
        light_bg="#F4F7FA",     # Subtle light background tint
        text_dark="#1F2328",    # Body text
        text_muted="#5B6470",   # Muted metadata text
        border="#D9DDE3",       # Thin table & card borders
        tint="#DAE9F7",         # Table header fill from reference
    ),
    "Clean Document": ThemeColors(
        name="Clean Document",
        primary="#1F2328",
        secondary="#5B6470",
        accent="#2F6FD1",
        dark_bg="#1F2328",
        light_bg="#F4F5F7",
        text_dark="#1F2328",
        text_muted="#5B6470",
        border="#D9DDE3",
        tint="#EAF1FB",
    ),
    "Executive Navy": ThemeColors(
        name="Executive Navy",
        primary="#0F172A",      # Slate 900
        secondary="#1E40AF",    # Blue 800
        accent="#0284C7",       # Sky 600
        dark_bg="#0B132B",
        light_bg="#F8FAFC",     # Slate 50
        text_dark="#0F172A",
        text_muted="#64748B",   # Slate 500
        border="#CBD5E1",
        tint="#E0F2FE",
    ),
    "Tech Emerald": ThemeColors(
        name="Tech Emerald",
        primary="#064E3B",      # Emerald 900
        secondary="#059669",    # Emerald 600
        accent="#10B981",       # Emerald 500
        dark_bg="#022C22",
        light_bg="#F0FDF4",     # Emerald 50
        text_dark="#064E3B",
        text_muted="#4B5563",
        border="#A7F3D0",
        tint="#ECFDF5",
    ),
    "Cyber Obsidian": ThemeColors(
        name="Cyber Obsidian",
        primary="#18181B",      # Zinc 900
        secondary="#6366F1",    # Indigo 500
        accent="#8B5CF6",       # Violet 500
        dark_bg="#09090B",
        light_bg="#F5F3FF",     # Violet 50
        text_dark="#18181B",
        text_muted="#6B7280",
        border="#DDD6FE",
        tint="#EDE9FE",
    ),
    "Crimson Velvet": ThemeColors(
        name="Crimson Velvet",
        primary="#881337",      # Rose 900
        secondary="#BE123C",    # Rose 700
        accent="#F43F5E",       # Rose 500
        dark_bg="#4C0519",
        light_bg="#FFF1F2",     # Rose 50
        text_dark="#4C0519",
        text_muted="#6B7280",
        border="#FECDD3",
        tint="#FFE4E6",
    ),
    "Nordic Minimalist": ThemeColors(
        name="Nordic Minimalist",
        primary="#27272A",      # Neutral Zinc
        secondary="#52525B",    # Neutral Zinc 600
        accent="#D97706",       # Amber 600 accent
        dark_bg="#18181B",
        light_bg="#FAFAFA",
        text_dark="#18181B",
        text_muted="#71717A",
        border="#E4E4E7",
        tint="#FEF3C7",
    )
}

def get_theme(name: str) -> ThemeColors:
    return THEMES.get(name, THEMES["Voltra Classic"])
