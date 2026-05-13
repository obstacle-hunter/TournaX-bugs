export const ELO_TIERS = [
  { name: "Bronze",   min: 0,    max: 999,  icon: "🥉" },
  { name: "Silver",   min: 1000, max: 1399, icon: "🥈" },
  { name: "Gold",     min: 1400, max: 1799, icon: "🥇" },
  { name: "Platinum", min: 1800, max: 2199, icon: "💎" },
  { name: "Diamond",  min: 2200, max: 2599, icon: "💠" },
  { name: "Pro",      min: 2600, max: Infinity, icon: "🏆" },
] as const;

export function getTierFromElo(elo: number): string {
  for (const tier of ELO_TIERS) {
    if (elo >= tier.min && elo <= tier.max) return tier.name;
  }
  return "Bronze";
}

export function calcEloChange(rank: number, totalPlayers: number): number {
  if (totalPlayers <= 1) return 0;
  const pct = rank / totalPlayers;
  if (rank === 1) return 40;
  if (pct <= 0.1) return 25;
  if (pct <= 0.25) return 15;
  if (pct <= 0.5) return 5;
  if (rank === totalPlayers) return -25;
  return -10;
}
