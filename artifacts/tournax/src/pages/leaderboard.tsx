import { useState } from "react";
import { AppLayout } from "@/components/layout/AppLayout";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { customFetch } from "@workspace/api-client-react";
import { useQuery } from "@tanstack/react-query";
import { Trophy, Swords, DollarSign, Medal, MapPin, Gamepad2, TrendingUp } from "lucide-react";
import { GoldCoin } from "@/components/ui/Coins";
import { cn } from "@/lib/utils";
import { useAuth } from "@/contexts/useAuth";
import { isImageAvatar, resolveAvatarSrc } from "@/lib/host-avatars";

const INDIA_STATES = [
  "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
  "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka",
  "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
  "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu",
  "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
  "Delhi", "Jammu & Kashmir", "Ladakh", "Chandigarh",
];

const STAT_OPTIONS = [
  { value: "wins",     label: "Wins",           icon: Trophy },
  { value: "earnings", label: "Earnings",        icon: DollarSign },
  { value: "matches",  label: "Matches Played",  icon: Swords },
  { value: "elo",      label: "ELO Rank",        icon: TrendingUp },
];

const ELO_TIERS: { name: string; icon: string; color: string }[] = [
  { name: "Bronze",   icon: "🥉", color: "text-amber-700 dark:text-amber-500" },
  { name: "Silver",   icon: "🥈", color: "text-slate-400" },
  { name: "Gold",     icon: "🥇", color: "text-yellow-400" },
  { name: "Platinum", icon: "💎", color: "text-cyan-400" },
  { name: "Diamond",  icon: "💠", color: "text-blue-400" },
  { name: "Pro",      icon: "🏆", color: "text-purple-400" },
];

function EloTierMini({ tier, elo }: { tier?: string; elo?: number }) {
  if (!tier) return null;
  const t = ELO_TIERS.find(t => t.name === tier) ?? ELO_TIERS[0];
  return (
    <span className={cn("flex items-center gap-0.5 text-xs font-bold", t.color)}>
      {t.icon} {tier} {elo !== undefined && <span className="text-muted-foreground font-normal">({elo})</span>}
    </span>
  );
}

interface LeaderboardEntry {
  rank: number;
  id: number;
  name: string;
  handle: string;
  avatar: string;
  game: string | null;
  state: string | null;
  city: string | null;
  totalMatches: number;
  wins: number;
  totalEarnings: number;
  elo?: number;
  eloTier?: string;
}

const rankColors = ["text-yellow-400", "text-slate-400", "text-amber-600"];
const rankBgs   = [
  "bg-yellow-400/10 border-yellow-400/30",
  "bg-slate-400/10 border-slate-400/30",
  "bg-amber-600/10 border-amber-600/30",
];

function RankBadge({ rank }: { rank: number }) {
  if (rank === 1) return <Trophy className="w-5 h-5 text-yellow-400 shrink-0" />;
  if (rank === 2) return <Medal  className="w-5 h-5 text-slate-400   shrink-0" />;
  if (rank === 3) return <Medal  className="w-5 h-5 text-amber-600   shrink-0" />;
  return (
    <span className="w-5 h-5 flex items-center justify-center text-xs font-bold text-muted-foreground shrink-0">
      #{rank}
    </span>
  );
}

function StatValue({ entry, type }: { entry: LeaderboardEntry; type: string }) {
  const isTop3 = entry.rank <= 3;
  if (type === "wins") return (
    <div className="text-right shrink-0">
      <div className={cn("font-bold text-sm", isTop3 ? rankColors[entry.rank - 1] : "text-foreground")}>{entry.wins}</div>
      <div className="text-[10px] text-muted-foreground">wins</div>
    </div>
  );
  if (type === "earnings") return (
    <div className="text-right shrink-0">
      <div className="font-bold text-sm text-green-400"><GoldCoin amount={entry.totalEarnings.toFixed(0)} /></div>
      <div className="text-[10px] text-muted-foreground">earned</div>
    </div>
  );
  if (type === "elo") return (
    <div className="text-right shrink-0">
      <div className={cn("font-bold text-sm", isTop3 ? rankColors[entry.rank - 1] : "text-foreground")}>{entry.elo ?? 1000}</div>
      <div className="text-[10px] text-muted-foreground">ELO pts</div>
    </div>
  );
  return (
    <div className="text-right shrink-0">
      <div className={cn("font-bold text-sm", isTop3 ? rankColors[entry.rank - 1] : "text-foreground")}>{entry.totalMatches}</div>
      <div className="text-[10px] text-muted-foreground">played</div>
    </div>
  );
}

function LeaderboardList({
  data, type, isLoading, currentUserId,
}: {
  data: LeaderboardEntry[] | undefined;
  type: string;
  isLoading: boolean;
  currentUserId?: number;
}) {
  if (isLoading) {
    return (
      <div className="space-y-2 mt-1">
        {[1, 2, 3, 4, 5].map(i => <Skeleton key={i} className="h-16 rounded-xl" />)}
      </div>
    );
  }
  if (!data?.length) {
    return (
      <div className="text-center py-16 text-muted-foreground text-sm">
        <Trophy className="w-8 h-8 mx-auto mb-2 opacity-30" />
        <p>No players found for this filter.</p>
        <p className="text-xs mt-1 opacity-70">Play some matches to appear here!</p>
      </div>
    );
  }

  return (
    <div className="space-y-2 mt-1">
      {data.map((entry) => {
        const isTop3 = entry.rank <= 3;
        const isMe   = entry.id === currentUserId;
        return (
          <div
            key={entry.id}
            className={cn(
              "flex items-center gap-3 rounded-xl px-4 py-3 border transition-colors",
              isMe     ? "border-primary/50 bg-primary/5 ring-1 ring-primary/20"
              : isTop3 ? rankBgs[entry.rank - 1]
              : "bg-card border-card-border",
            )}
          >
            <RankBadge rank={entry.rank} />
            <div className="w-9 h-9 rounded-xl bg-primary/20 flex items-center justify-center text-lg shrink-0 overflow-hidden">
              {entry.avatar && isImageAvatar(entry.avatar)
                ? <img src={resolveAvatarSrc(entry.avatar)} alt="" className="w-full h-full object-cover" />
                : <span>{entry.avatar || "🎮"}</span>}
            </div>
            <div className="flex-1 min-w-0">
              <div className={cn(
                "font-semibold text-sm truncate",
                isMe ? "text-primary" : isTop3 ? rankColors[entry.rank - 1] : "",
              )}>
                {entry.name}
                {isMe && (
                  <span className="ml-1.5 text-[9px] bg-primary/15 text-primary px-1.5 py-0.5 rounded-full font-bold uppercase">You</span>
                )}
              </div>
              <div className="text-xs text-muted-foreground flex items-center gap-1 flex-wrap">
                <span>@{entry.handle}</span>
                {entry.eloTier && <><span className="opacity-40">·</span><EloTierMini tier={entry.eloTier} /></>}
                {entry.state && (
                  <span className="flex items-center gap-0.5">
                    <span className="opacity-40">·</span>
                    <MapPin className="w-2.5 h-2.5 opacity-60" />
                    <span>{entry.state}</span>
                  </span>
                )}
              </div>
            </div>
            <StatValue entry={entry} type={type} />
          </div>
        );
      })}
    </div>
  );
}

export default function LeaderboardPage() {
  const { user } = useAuth();
  const userGame = (user as any)?.game as string | null | undefined;

  const [timeframe, setTimeframe] = useState("all");
  const [statType,  setStatType]  = useState("wins");
  const [stateFilter, setStateFilter] = useState("all");

  const apiUrl = `/api/leaderboard?game=${encodeURIComponent(userGame ?? "")}&type=${statType}&timeframe=${timeframe}${stateFilter !== "all" ? `&scope=state&state=${encodeURIComponent(stateFilter)}` : ""}`;

  const { data, isLoading } = useQuery<LeaderboardEntry[]>({
    queryKey: ["leaderboard", userGame, statType, timeframe, stateFilter],
    queryFn: () => customFetch(apiUrl),
    enabled: !!userGame,
  });

  const StatIcon = STAT_OPTIONS.find(s => s.value === statType)?.icon ?? Trophy;

  if (!userGame) {
    return (
      <AppLayout title="Leaderboard">
        <div className="flex flex-col items-center justify-center py-20 text-center px-6">
          <Gamepad2 className="w-12 h-12 text-muted-foreground/40 mb-4" />
          <p className="font-semibold text-foreground mb-1">Game Select Nahi Kiya</p>
          <p className="text-sm text-muted-foreground">Profile mein apna game select karo, fir leaderboard dikhega.</p>
        </div>
      </AppLayout>
    );
  }

  return (
    <AppLayout title="Leaderboard">
      <div className="space-y-3 pb-4">

        {/* ── Game badge (locked to user's game) ── */}
        <div className="bg-gradient-to-r from-primary/20 via-primary/10 to-transparent rounded-2xl px-4 py-3 flex items-center gap-2.5 border border-primary/20">
          <Gamepad2 className="w-5 h-5 text-primary shrink-0" />
          <div className="flex-1 min-w-0">
            <p className="text-[10px] text-muted-foreground uppercase tracking-wide font-semibold">Game</p>
            <p className="text-sm font-bold text-foreground truncate">{userGame}</p>
          </div>
          <span className="text-[10px] bg-primary/15 text-primary border border-primary/30 px-2.5 py-1 rounded-full font-semibold shrink-0">
            My Game
          </span>
        </div>

        {/* ── Filters row ── */}
        <div className="grid grid-cols-3 gap-2">
          {/* Timeframe toggle */}
          <div className="flex bg-secondary rounded-lg p-0.5 h-9">
            <button
              onClick={() => setTimeframe("all")}
              className={`flex-1 rounded-md text-[11px] font-medium transition-all ${timeframe === "all" ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"}`}
            >
              All Time
            </button>
            <button
              onClick={() => setTimeframe("week")}
              className={`flex-1 rounded-md text-[11px] font-medium transition-all ${timeframe === "week" ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"}`}
            >
              Week
            </button>
          </div>

          {/* State filter */}
          <Select value={stateFilter} onValueChange={setStateFilter}>
            <SelectTrigger className="h-9 text-xs">
              <div className="flex items-center gap-1.5 min-w-0">
                <MapPin className="w-3.5 h-3.5 shrink-0 text-primary" />
                <span className="truncate">
                  {stateFilter === "all" ? "All States" : stateFilter}
                </span>
              </div>
            </SelectTrigger>
            <SelectContent className="max-h-64">
              <SelectItem value="all">All States</SelectItem>
              {INDIA_STATES.map(s => (
                <SelectItem key={s} value={s}>{s}</SelectItem>
              ))}
            </SelectContent>
          </Select>

          {/* Stat type filter */}
          <Select value={statType} onValueChange={setStatType}>
            <SelectTrigger className="h-9 text-xs">
              <div className="flex items-center gap-1.5 min-w-0">
                <StatIcon className="w-3.5 h-3.5 shrink-0 text-primary" />
                <span className="truncate">{STAT_OPTIONS.find(s => s.value === statType)?.label}</span>
              </div>
            </SelectTrigger>
            <SelectContent>
              {STAT_OPTIONS.map(s => (
                <SelectItem key={s.value} value={s.value}>
                  <div className="flex items-center gap-2">
                    <s.icon className="w-3.5 h-3.5 text-primary" />
                    {s.label}
                  </div>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {/* Active state chip */}
        {stateFilter !== "all" && (
          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1.5 bg-primary/10 border border-primary/25 text-primary text-xs font-semibold px-3 py-1.5 rounded-full">
              <MapPin className="w-3 h-3" />
              {stateFilter}
              <button onClick={() => setStateFilter("all")} className="ml-1 hover:opacity-70">✕</button>
            </div>
          </div>
        )}

        {/* ── List ── */}
        <LeaderboardList
          data={data}
          type={statType}
          isLoading={isLoading}
          currentUserId={user?.id}
        />
      </div>
    </AppLayout>
  );
}
