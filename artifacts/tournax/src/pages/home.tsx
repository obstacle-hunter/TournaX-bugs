import { useState, useEffect, useRef } from "react";
import { Link } from "wouter";
import { Search, Users, Trophy, SlidersHorizontal, X, Check, Flame, Coins, CheckCircle2, Gamepad2, Sparkles, ArrowRight, Crown } from "lucide-react";
import { customFetch } from "@workspace/api-client-react";
import { useAuth } from "@/contexts/useAuth";
import { AppLayout } from "@/components/layout/AppLayout";
import { MatchCard } from "@/components/match/MatchCard";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

const STREAK_SESSION_KEY = "tournax_streak_popup_shown";
const STORE_FOCUS_KEY = "tournax_store_focus_item";

interface MilestoneInfo {
  day: number;
  reward: string;
  emoji: string;
  type: string;
  bonusCoins: number;
}

interface MilestoneReward {
  itemId: string;
  name: string;
  emoji: string;
  bonusCoins: number;
}

interface CheckinResult {
  claimed: boolean;
  bonus: number;
  baseBonus?: number;
  silverCoins: number;
  loginStreak: number;
  maxStreak?: number;
  milestones?: MilestoneInfo[];
  milestoneReward?: MilestoneReward | null;
}

const MILESTONES: MilestoneInfo[] = [
  { day: 3,  reward: "Warrior Badge",      emoji: "⚔️", type: "badge",    bonusCoins: 30 },
  { day: 7,  reward: "Fire Ring Frame",     emoji: "🔥", type: "frame",    bonusCoins: 50 },
  { day: 15, reward: "Rain Banner Effect",  emoji: "🌧️", type: "banner",   bonusCoins: 75 },
  { day: 30, reward: "Neon Ring Frame",     emoji: "⚡", type: "frame",    bonusCoins: 100 },
  { day: 45, reward: "Firestorm Banner",    emoji: "🔥", type: "banner",   bonusCoins: 150 },
  { day: 60, reward: "Legend Aura + Badge", emoji: "👑", type: "legendary",bonusCoins: 250 },
];


function DailyStreakPopup({ result, onClose }: { result: CheckinResult; onClose: () => void }) {
  const streak = result.loginStreak;
  const milestones = result.milestones ?? MILESTONES;
  const milestoneReward = result.milestoneReward;
  const isMilestone = !!milestoneReward;

  const nextMilestone = MILESTONES.find(m => m.day > streak);
  const daysToNext = nextMilestone ? nextMilestone.day - streak : 0;
  const lastMilestonePassed = MILESTONES.filter(m => m.day <= streak).pop();

  // Build 60-day calendar grid
  const TOTAL_DAYS = 60;
  const milestoneSet = new Set(MILESTONES.map(m => m.day));

  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Scroll so today's day is roughly centered
    if (scrollRef.current) {
      const dayWidth = 44; // px per cell approx
      const containerWidth = scrollRef.current.clientWidth;
      const targetScroll = (streak - 1) * dayWidth - containerWidth / 2 + dayWidth / 2;
      scrollRef.current.scrollLeft = Math.max(0, targetScroll);
    }
  }, [streak]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center sm:items-center p-0 sm:p-4"
      style={{ backgroundColor: "rgba(0,0,0,0.80)", backdropFilter: "blur(6px)" }}
      onClick={onClose}
    >
      <div
        className="relative w-full sm:max-w-sm rounded-t-3xl sm:rounded-3xl overflow-hidden shadow-2xl"
        onClick={e => e.stopPropagation()}
        style={{ animation: "daily-popup-in 0.45s cubic-bezier(0.34,1.56,0.64,1) both" }}
      >
        {/* Background gradient */}
        <div
          className="absolute inset-0"
          style={{
            background: isMilestone
              ? "linear-gradient(160deg, #1a0a2e 0%, #0f1e3a 40%, #1a1008 100%)"
              : "linear-gradient(160deg, #0a1628 0%, #0f1e2e 50%, #0a1218 100%)",
          }}
        />

        {/* Milestone: glowing particles */}
        {isMilestone && (
          <div className="absolute inset-0 overflow-hidden pointer-events-none">
            {[...Array(16)].map((_, i) => (
              <div
                key={i}
                className="absolute w-1 h-1 rounded-full"
                style={{
                  background: i % 3 === 0 ? "#facc15" : i % 3 === 1 ? "#f97316" : "#a78bfa",
                  left: `${5 + (i * 6.2) % 90}%`,
                  top: `${10 + (i * 7.3) % 80}%`,
                  animation: `particle-float ${1.5 + (i % 4) * 0.4}s ease-in-out ${(i * 0.15) % 1}s infinite alternate`,
                  opacity: 0.7,
                }}
              />
            ))}
          </div>
        )}

        {/* Non-milestone: subtle grid */}
        {!isMilestone && (
          <div className="absolute inset-0 overflow-hidden pointer-events-none opacity-10"
            style={{ backgroundImage: "radial-gradient(circle, rgba(59,130,246,0.4) 1px, transparent 1px)", backgroundSize: "28px 28px" }}
          />
        )}

        <div className="relative z-10 pb-safe">
          {/* Header */}
          <div className="flex items-center justify-between px-5 pt-5 pb-2">
            <div className="flex items-center gap-2">
              <div className={cn(
                "w-8 h-8 rounded-xl flex items-center justify-center",
                isMilestone ? "bg-yellow-400/20 border border-yellow-400/40" : "bg-orange-500/20 border border-orange-400/30"
              )}>
                {isMilestone ? <Crown className="w-4 h-4 text-yellow-400" /> : <Flame className="w-4 h-4 text-orange-400" />}
              </div>
              <div>
                <p className={cn("text-[11px] font-bold uppercase tracking-widest", isMilestone ? "text-yellow-400" : "text-orange-400")}>
                  {isMilestone ? "🎉 Milestone Reached!" : "Daily Check-in"}
                </p>
                <p className="text-[10px] text-white/40">Login Streak</p>
              </div>
            </div>
            <button
              onClick={onClose}
              className="w-7 h-7 rounded-full bg-white/10 hover:bg-white/20 flex items-center justify-center transition-colors"
            >
              <X className="w-3.5 h-3.5 text-white/60" />
            </button>
          </div>

          {/* Hero Streak Number */}
          <div className="text-center px-5 py-3">
            <div className="relative inline-flex flex-col items-center">
              {isMilestone ? (
                <div className="relative">
                  <div className="text-7xl font-black leading-none"
                    style={{ background: "linear-gradient(135deg, #facc15, #f97316, #ec4899)", WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent" }}>
                    {streak}
                  </div>
                  <div className="absolute -top-2 -right-4">
                    <span className="text-2xl" style={{ animation: "star-pop 0.6s ease-out both" }}>✨</span>
                  </div>
                </div>
              ) : (
                <div className="text-7xl font-black text-white leading-none"
                  style={{ textShadow: "0 0 40px rgba(251,146,60,0.4)" }}>
                  {streak}
                </div>
              )}
              <p className="text-white/50 text-xs mt-1 font-medium">
                {streak === 1 ? "First day! Keep it up 🔥" : `${streak} days in a row!`}
              </p>
            </div>
          </div>

          {/* Milestone Reward Unlocked */}
          {isMilestone && milestoneReward && (
            <div className="mx-5 mb-3 rounded-2xl overflow-hidden border border-yellow-400/30"
              style={{ background: "linear-gradient(135deg, rgba(250,204,21,0.12), rgba(249,115,22,0.08))", animation: "reward-glow 2s ease-in-out infinite alternate" }}>
              <div className="px-4 py-3 flex items-center gap-3">
                <div className="w-12 h-12 rounded-xl bg-yellow-400/20 border border-yellow-400/30 flex items-center justify-center shrink-0 text-2xl"
                  style={{ animation: "star-pop 0.5s ease-out both" }}>
                  {milestoneReward.emoji}
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-yellow-400 font-bold text-sm">Unlocked!</p>
                  <p className="text-white font-semibold text-sm truncate">{milestoneReward.name}</p>
                  <p className="text-yellow-300/60 text-[11px]">+{milestoneReward.bonusCoins} bonus coins included</p>
                </div>
                <div className="shrink-0">
                  <Link href="/store" onClick={() => { sessionStorage.setItem(STORE_FOCUS_KEY, milestoneReward.itemId); onClose(); }}
                    className="flex items-center gap-1 text-[11px] font-bold text-yellow-400 border border-yellow-400/30 rounded-full px-2.5 py-1 bg-yellow-400/10 hover:bg-yellow-400/20 transition-colors">
                    Equip <ArrowRight className="w-3 h-3" />
                  </Link>
                </div>
              </div>
            </div>
          )}

          {/* Coins earned today */}
          {result.claimed && (
            <div className="mx-5 mb-3 bg-white/5 border border-white/10 rounded-2xl px-4 py-2.5 flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-amber-400/15 border border-amber-400/25 flex items-center justify-center shrink-0">
                <Coins className="w-4 h-4 text-amber-400" />
              </div>
              <div className="flex-1">
                <p className="text-amber-300 font-bold text-sm">+{result.bonus} Silver Coins</p>
                <p className="text-white/30 text-[10px]">Claimed today{result.baseBonus ? ` (base ${result.baseBonus} + ${result.bonus - (result.baseBonus ?? 0)} milestone)` : ""}</p>
              </div>
              <Sparkles className="w-4 h-4 text-amber-300 shrink-0 animate-pulse" />
            </div>
          )}

          {!result.claimed && (
            <div className="mx-5 mb-3 bg-white/5 border border-white/10 rounded-2xl px-4 py-2.5 flex items-center gap-3">
              <CheckCircle2 className="w-5 h-5 text-green-400 shrink-0" />
              <div>
                <p className="text-white/70 font-semibold text-sm">Already checked in today</p>
                <p className="text-white/30 text-[10px]">Come back tomorrow for more coins!</p>
              </div>
            </div>
          )}

          {/* 60-day Calendar Grid */}
          <div className="px-5 mb-3">
            <div className="flex items-center justify-between mb-2">
              <p className="text-[10px] font-bold text-white/40 uppercase tracking-widest">60-Day Login Journey</p>
              <p className="text-[10px] text-white/30">{streak}/60</p>
            </div>
            {/* Progress bar */}
            <div className="h-1.5 bg-white/10 rounded-full overflow-hidden mb-3">
              <div
                className="h-full rounded-full transition-all duration-700"
                style={{
                  width: `${Math.min(100, (streak / 60) * 100)}%`,
                  background: "linear-gradient(90deg, #3b82f6, #8b5cf6, #f59e0b)"
                }}
              />
            </div>

            {/* Scrollable day grid */}
            <div
              ref={scrollRef}
              className="flex gap-1.5 overflow-x-auto pb-1.5 scrollbar-hide"
              style={{ scrollbarWidth: "none" }}
            >
              {Array.from({ length: TOTAL_DAYS }, (_, i) => {
                const day = i + 1;
                const isPast = day < streak;
                const isToday = day === streak;
                const isFuture = day > streak;
                const ms = MILESTONES.find(m => m.day === day);

                return (
                  <div
                    key={day}
                    className={cn(
                      "relative flex flex-col items-center justify-center rounded-xl shrink-0 transition-all",
                      ms ? "w-11 h-14" : "w-9 h-11",
                      isPast && !ms && "bg-green-500/20 border border-green-500/30",
                      isPast && ms && "bg-yellow-400/20 border border-yellow-400/40",
                      isToday && !ms && "bg-blue-500/25 border-2 border-blue-400",
                      isToday && ms && "bg-gradient-to-b from-yellow-400/30 to-orange-400/20 border-2 border-yellow-400",
                      isFuture && !ms && "bg-white/5 border border-white/10",
                      isFuture && ms && "bg-white/8 border border-white/20",
                    )}
                    style={isToday ? { boxShadow: ms ? "0 0 12px 2px rgba(250,204,21,0.3)" : "0 0 10px 2px rgba(59,130,246,0.3)" } : undefined}
                  >
                    {/* Milestone star indicator */}
                    {ms && (
                      <div className={cn(
                        "absolute -top-1 -right-1 w-4 h-4 rounded-full flex items-center justify-center text-[9px]",
                        isPast || isToday ? "bg-yellow-400" : "bg-white/20"
                      )}>
                        {ms.type === "legendary" ? "👑" : ms.type === "badge" ? "⚔️" : ms.type === "banner" ? "🌟" : "✨"}
                      </div>
                    )}

                    {isPast ? (
                      <Check className={cn("w-3.5 h-3.5", ms ? "text-yellow-400" : "text-green-400")} />
                    ) : isToday ? (
                      <Flame className={cn("w-3.5 h-3.5", ms ? "text-yellow-400 animate-pulse" : "text-blue-400 animate-pulse")} />
                    ) : (
                      <span className={cn("text-[9px] font-bold", ms ? "text-white/60" : "text-white/25")}>{day}</span>
                    )}

                    {ms && (
                      <span className="text-[8px] font-bold text-center leading-tight mt-0.5" style={{ color: isPast || isToday ? "#facc15" : "rgba(255,255,255,0.3)" }}>
                        D{day}
                      </span>
                    )}
                    {!ms && (isPast || isToday) && (
                      <span className={cn("text-[7px] font-medium mt-0.5", isPast ? "text-green-400/60" : "text-blue-300/80")}>{day}</span>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Next Milestone teaser */}
          {nextMilestone && (
            <div className="mx-5 mb-3 bg-white/5 border border-white/10 rounded-2xl px-4 py-2.5 flex items-center gap-3">
              <div className="w-8 h-8 rounded-lg bg-white/10 flex items-center justify-center shrink-0 text-base">
                {nextMilestone.emoji}
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-white/70 text-xs font-semibold truncate">Next: {nextMilestone.reward}</p>
                <p className="text-white/30 text-[10px]">{daysToNext} more day{daysToNext !== 1 ? "s" : ""} · +{nextMilestone.bonusCoins} coins</p>
              </div>
              <div className="shrink-0 flex items-center gap-0.5">
                {Array.from({ length: Math.min(5, daysToNext) }, (_, i) => (
                  <div key={i} className="w-1.5 h-1.5 rounded-full bg-white/15" />
                ))}
                {daysToNext > 5 && <span className="text-[9px] text-white/25 ml-0.5">+{daysToNext - 5}</span>}
              </div>
            </div>
          )}

          {streak >= 60 && (
            <div className="mx-5 mb-3 bg-gradient-to-r from-yellow-400/15 to-orange-400/10 border border-yellow-400/30 rounded-2xl px-4 py-2.5 text-center">
              <p className="text-yellow-400 font-bold text-sm">🏆 LEGENDARY STATUS</p>
              <p className="text-white/50 text-[10px] mt-0.5">You've completed the 60-day journey!</p>
            </div>
          )}

          {/* All milestones quick list */}
          <div className="mx-5 mb-4">
            <p className="text-[10px] font-bold text-white/30 uppercase tracking-widest mb-2">Milestone Rewards</p>
            <div className="grid grid-cols-3 gap-1.5">
              {MILESTONES.map(ms => {
                const passed = streak >= ms.day;
                return (
                  <div key={ms.day} className={cn(
                    "rounded-xl px-2 py-2 flex flex-col items-center gap-0.5 border transition-all",
                    passed
                      ? "bg-yellow-400/10 border-yellow-400/30"
                      : "bg-white/4 border-white/8"
                  )}>
                    <span className="text-base">{ms.emoji}</span>
                    <p className={cn("text-[9px] font-bold", passed ? "text-yellow-400" : "text-white/30")}>Day {ms.day}</p>
                    <p className={cn("text-[8px] leading-tight text-center", passed ? "text-white/60" : "text-white/20")}>
                      {ms.reward.split(" ").slice(0, 2).join(" ")}
                    </p>
                    {passed && <Check className="w-2.5 h-2.5 text-green-400 mt-0.5" />}
                  </div>
                );
              })}
            </div>
          </div>

          {/* CTA */}
          <div className="px-5 pb-5">
            <Button
              className={cn(
                "w-full rounded-2xl font-bold text-sm h-11",
                isMilestone
                  ? "bg-gradient-to-r from-yellow-400 to-orange-500 text-black hover:from-yellow-300 hover:to-orange-400"
                  : "bg-white/15 hover:bg-white/25 text-white border border-white/20"
              )}
              onClick={onClose}
            >
              <Gamepad2 className="w-4 h-4 mr-1.5" />
              {isMilestone ? "Claim & Play!" : "Let's Play!"}
            </Button>
          </div>
        </div>
      </div>

      <style>{`
        @keyframes daily-popup-in {
          from { opacity: 0; transform: translateY(60px) scale(0.92); }
          to { opacity: 1; transform: translateY(0) scale(1); }
        }
        @keyframes star-pop {
          0% { transform: scale(0) rotate(-20deg); opacity: 0; }
          70% { transform: scale(1.3) rotate(5deg); opacity: 1; }
          100% { transform: scale(1) rotate(0deg); opacity: 1; }
        }
        @keyframes particle-float {
          from { transform: translateY(0) scale(1); opacity: 0.5; }
          to { transform: translateY(-12px) scale(1.4); opacity: 1; }
        }
        @keyframes reward-glow {
          from { box-shadow: 0 0 0 0 rgba(250,204,21,0); }
          to { box-shadow: 0 0 16px 2px rgba(250,204,21,0.15); }
        }
        .scrollbar-hide::-webkit-scrollbar { display: none; }
        .scrollbar-hide { -ms-overflow-style: none; scrollbar-width: none; }
      `}</style>
    </div>
  );
}

const FF_CATEGORIES = ["Battle Royale", "Clash Squad", "Lone Wolf"];
const BGMI_CATEGORIES = ["Classic", "TDM"];

const FF_MAPS = ["Bermuda", "Kalahari", "Purgatory", "Alps", "Nextera", "Aden", "Bermuda Remastered"];
const BGMI_MAPS = ["Erangel", "Miramar", "Sanhok", "Vikendi", "Livik", "Karakin", "Nusa"];

const MODES = ["Solo", "Duo", "Squad"];

interface Filters {
  category: string;
  mode: string;
  map: string;
  paid: "" | "free" | "paid";
}

function FilterSheet({
  open,
  onClose,
  filters,
  onChange,
  game,
  isEsportsPlayer,
}: {
  open: boolean;
  onClose: () => void;
  filters: Filters;
  onChange: (f: Filters) => void;
  game: string;
  isEsportsPlayer: boolean;
}) {
  const [local, setLocal] = useState<Filters>(filters);
  const isFF = game === "Free Fire";
  const isBGMI = game === "BGMI";
  const baseCategories = isFF ? FF_CATEGORIES : isBGMI ? BGMI_CATEGORIES : [];
  const allCategories = baseCategories;
  const maps = isFF ? FF_MAPS : isBGMI ? BGMI_MAPS : [];

  useEffect(() => { if (open) setLocal(filters); }, [open]);

  const handleApply = () => { onChange(local); onClose(); };
  const handleClear = () => {
    const cleared: Filters = { category: "", mode: "", map: "", paid: "" };
    setLocal(cleared);
    onChange(cleared);
    onClose();
  };

  const activeCount = [filters.category, filters.mode, filters.map, filters.paid].filter(Boolean).length;

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-[60] flex flex-col justify-end">
      <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onClose} />
      <div className="relative bg-card border-t border-card-border rounded-t-2xl max-h-[85vh] overflow-y-auto">
        <div className="sticky top-0 bg-card border-b border-card-border px-4 py-3 flex items-center justify-between z-10">
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="w-4 h-4 text-primary" />
            <span className="font-semibold text-sm">Filters</span>
            {activeCount > 0 && (
              <span className="text-xs font-bold bg-primary text-primary-foreground rounded-full w-5 h-5 flex items-center justify-center">
                {activeCount}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {activeCount > 0 && (
              <button onClick={handleClear} className="text-xs text-muted-foreground hover:text-foreground underline">
                Clear all
              </button>
            )}
            <button onClick={onClose} className="text-muted-foreground hover:text-foreground">
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        <div className="p-4 space-y-5 pb-8">
          {allCategories.length > 0 && (
            <div className="space-y-2">
              <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">Category</p>
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => setLocal(l => ({ ...l, category: "" }))}
                  className={cn(
                    "px-3 py-1.5 rounded-full text-xs font-medium border transition-all",
                    !local.category ? "bg-primary text-primary-foreground border-primary" : "bg-secondary text-muted-foreground border-border"
                  )}
                >
                  All
                </button>
                {allCategories.map((cat) => (
                  <button
                    key={cat}
                    onClick={() => setLocal(l => ({ ...l, category: l.category === cat ? "" : cat }))}
                    className={cn(
                      "px-3 py-1.5 rounded-full text-xs font-medium border transition-all flex items-center gap-1",
                      local.category === cat ? "bg-primary text-primary-foreground border-primary" : "bg-secondary text-muted-foreground border-border"
                    )}
                  >
                    {local.category === cat && <Check className="w-3 h-3" />}
                    {cat}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-2">
            <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">Mode</p>
            <div className="flex gap-2">
              <button
                onClick={() => setLocal(l => ({ ...l, mode: "" }))}
                className={cn(
                  "flex-1 py-2 rounded-xl text-xs font-medium border transition-all",
                  !local.mode ? "bg-primary text-primary-foreground border-primary" : "bg-secondary text-muted-foreground border-border"
                )}
              >
                All
              </button>
              {MODES.map((m) => (
                <button
                  key={m}
                  onClick={() => setLocal(l => ({ ...l, mode: l.mode === m ? "" : m }))}
                  className={cn(
                    "flex-1 py-2 rounded-xl text-xs font-medium border transition-all",
                    local.mode === m ? "bg-primary text-primary-foreground border-primary" : "bg-secondary text-muted-foreground border-border"
                  )}
                >
                  {m}
                </button>
              ))}
            </div>
          </div>

          {maps.length > 0 && (
            <div className="space-y-2">
              <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">Map</p>
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => setLocal(l => ({ ...l, map: "" }))}
                  className={cn(
                    "px-3 py-1.5 rounded-full text-xs font-medium border transition-all",
                    !local.map ? "bg-primary text-primary-foreground border-primary" : "bg-secondary text-muted-foreground border-border"
                  )}
                >
                  Any Map
                </button>
                {maps.map((map) => (
                  <button
                    key={map}
                    onClick={() => setLocal(l => ({ ...l, map: l.map === map ? "" : map }))}
                    className={cn(
                      "px-3 py-1.5 rounded-full text-xs font-medium border transition-all flex items-center gap-1",
                      local.map === map ? "bg-primary text-primary-foreground border-primary" : "bg-secondary text-muted-foreground border-border"
                    )}
                  >
                    {local.map === map && <Check className="w-3 h-3" />}
                    {map}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-2">
            <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">Entry Type</p>
            <div className="flex gap-2">
              {[
                { val: "" as const, label: "All" },
                { val: "free" as const, label: "Free" },
                { val: "paid" as const, label: "Paid" },
              ].map(({ val, label }) => (
                <button
                  key={val || "all"}
                  onClick={() => setLocal(l => ({ ...l, paid: val }))}
                  className={cn(
                    "flex-1 py-2 rounded-xl text-xs font-medium border transition-all",
                    local.paid === val ? "bg-primary text-primary-foreground border-primary" : "bg-secondary text-muted-foreground border-border"
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <Button className="w-full" onClick={handleApply}>
            Apply Filters{activeCount > 0 ? ` (${activeCount})` : ""}
          </Button>
        </div>
      </div>
    </div>
  );
}

function MatchesList({
  game,
  filters,
  search,
}: {
  game: string;
  filters: Filters;
  search: string;
}) {
  const [matches, setMatches] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const { user } = useAuth();

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (game) params.set("game", game);
    if (filters.category) params.set("category", filters.category);
    if (filters.mode) {
      const teamSize = filters.mode === "Solo" ? "1" : filters.mode === "Duo" ? "2" : "4";
      params.set("teamSize", teamSize);
    }
    if (filters.map) params.set("map", filters.map);
    if (filters.paid) params.set("paid", filters.paid);
    if (search) params.set("search", search);

    customFetch<any[]>(`/api/matches?${params.toString()}`)
      .then((data) => setMatches((data ?? []).filter((m: any) => m.status !== "completed")))
      .catch(() => setMatches([]))
      .finally(() => setLoading(false));
  }, [game, filters.category, filters.mode, filters.map, filters.paid, search]);

  if (loading) {
    return (
      <div className="space-y-3">
        {[1, 2, 3].map((i) => <Skeleton key={i} className="h-44 rounded-xl" />)}
      </div>
    );
  }

  const isPlayer = user?.role === "player";
  const hasFollowing = isPlayer && matches.some((m: any) => !m.isRecommended);
  const hasRecommended = isPlayer && matches.some((m: any) => m.isRecommended);

  if (matches.length === 0) {
    return (
      <div className="text-center py-16">
        <div className="text-4xl mb-3">🎮</div>
        <h3 className="font-semibold text-base mb-1">No matches found</h3>
        <p className="text-muted-foreground text-sm mb-4">
          {search ? "Try a different search term" : "Try adjusting your filters or check back later"}
        </p>
        {isPlayer && !search && (
          <Link href="/explore">
            <Button variant="outline" className="gap-2">
              <Users className="w-4 h-4" /> Find Hosts to Follow
            </Button>
          </Link>
        )}
      </div>
    );
  }

  if (isPlayer && (hasFollowing || hasRecommended)) {
    const followingMatches = matches.filter((m: any) => !m.isRecommended);
    const recommendedMatches = matches.filter((m: any) => m.isRecommended);
    return (
      <div className="space-y-6">
        {followingMatches.length > 0 && (
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-foreground">Following</h2>
              <span className="text-xs text-muted-foreground bg-secondary/60 px-2 py-0.5 rounded-full">{followingMatches.length}</span>
            </div>
            <div className="flex flex-col gap-2">
              {followingMatches.map((match) => <MatchCard key={match.id} match={match} />)}
            </div>
          </div>
        )}
        {recommendedMatches.length > 0 && (
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-foreground">Recommended</h2>
              <span className="text-xs font-medium bg-primary/15 text-primary border border-primary/30 px-2 py-0.5 rounded-full">For You</span>
            </div>
            <div className="flex flex-col gap-2">
              {recommendedMatches.map((match) => <MatchCard key={match.id} match={match} />)}
            </div>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      {matches.map((match) => <MatchCard key={match.id} match={match} />)}
    </div>
  );
}

export default function HomePage() {
  const [search, setSearch] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [filterOpen, setFilterOpen] = useState(false);
  const [filters, setFilters] = useState<Filters>({ category: "", mode: "", map: "", paid: "" });
  const [streakResult, setStreakResult] = useState<CheckinResult | null>(null);
  const [streakPopupOpen, setStreakPopupOpen] = useState(false);
  const { user } = useAuth();
  const searchTimer = useRef<any>(null);

  useEffect(() => {
    if (!user) return;
    const alreadyShown = sessionStorage.getItem(STREAK_SESSION_KEY);
    if (alreadyShown) return;
    customFetch<CheckinResult>("/api/auth/daily-checkin", { method: "POST" })
      .then((data) => {
        setStreakResult(data);
        setStreakPopupOpen(true);
        sessionStorage.setItem(STREAK_SESSION_KEY, "1");
      })
      .catch(() => {});
  }, [user]);

  const playerGame = user?.role === "player" ? (user as any).game : null;
  const isEsportsPlayer = user?.role === "player" ? Boolean((user as any).isEsportsPlayer) : false;
  const isGamePlayer = playerGame === "Free Fire" || playerGame === "BGMI";

  const activeFilterCount = [filters.category, filters.mode, filters.map, filters.paid].filter(Boolean).length;

  const handleSearchChange = (val: string) => {
    setSearchInput(val);
    if (searchTimer.current) clearTimeout(searchTimer.current);
    searchTimer.current = setTimeout(() => setSearch(val), 400);
  };

  const gameLabel = playerGame === "Free Fire" ? "🔥 Free Fire" : playerGame === "BGMI" ? "🎯 BGMI" : null;

  return (
    <AppLayout>
      {streakPopupOpen && streakResult && (
        <DailyStreakPopup result={streakResult} onClose={() => setStreakPopupOpen(false)} />
      )}
      <div className="space-y-3">
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-xl font-bold">
                {gameLabel ?? "Tournaments"}
              </h1>
              <p className="text-muted-foreground text-xs">
                {isGamePlayer ? "Find and join tournaments" : "Join a match and compete"}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {isEsportsPlayer && (
                <span className="flex items-center gap-1 text-xs font-semibold bg-yellow-500/15 text-yellow-400 border border-yellow-500/30 px-2 py-1 rounded-full">
                  <Trophy className="w-3 h-3" /> Esports
                </span>
              )}
              {isGamePlayer && (
                <button
                  onClick={() => setFilterOpen(true)}
                  className={cn(
                    "relative flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-medium transition-all",
                    activeFilterCount > 0
                      ? "bg-primary/10 border-primary text-primary"
                      : "bg-secondary border-border text-muted-foreground hover:text-foreground"
                  )}
                >
                  <SlidersHorizontal className="w-3.5 h-3.5" />
                  <span>Filter</span>
                  {activeFilterCount > 0 && (
                    <span className="absolute -top-1.5 -right-1.5 w-4 h-4 bg-primary text-primary-foreground text-[10px] font-bold rounded-full flex items-center justify-center">
                      {activeFilterCount}
                    </span>
                  )}
                </button>
              )}
            </div>
          </div>

          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
            <Input
              type="search"
              placeholder="Search by game, mode, code..."
              className="pl-9 pr-9"
              value={searchInput}
              onChange={(e) => handleSearchChange(e.target.value)}
            />
            {searchInput && (
              <button
                onClick={() => { setSearchInput(""); setSearch(""); }}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
              >
                <X className="w-4 h-4" />
              </button>
            )}
          </div>

          {activeFilterCount > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {filters.category && (
                <span className="inline-flex items-center gap-1 text-xs bg-primary/10 text-primary border border-primary/30 px-2 py-0.5 rounded-full">
                  {filters.category}
                  <button onClick={() => setFilters(f => ({ ...f, category: "" }))}><X className="w-3 h-3" /></button>
                </span>
              )}
              {filters.mode && (
                <span className="inline-flex items-center gap-1 text-xs bg-primary/10 text-primary border border-primary/30 px-2 py-0.5 rounded-full">
                  {filters.mode}
                  <button onClick={() => setFilters(f => ({ ...f, mode: "" }))}><X className="w-3 h-3" /></button>
                </span>
              )}
              {filters.map && (
                <span className="inline-flex items-center gap-1 text-xs bg-primary/10 text-primary border border-primary/30 px-2 py-0.5 rounded-full">
                  {filters.map}
                  <button onClick={() => setFilters(f => ({ ...f, map: "" }))}><X className="w-3 h-3" /></button>
                </span>
              )}
              {filters.paid && (
                <span className="inline-flex items-center gap-1 text-xs bg-primary/10 text-primary border border-primary/30 px-2 py-0.5 rounded-full">
                  {filters.paid === "free" ? "Free" : "Paid"}
                  <button onClick={() => setFilters(f => ({ ...f, paid: "" }))}><X className="w-3 h-3" /></button>
                </span>
              )}
            </div>
          )}
        </div>

        <MatchesList
          game={isGamePlayer ? playerGame : ""}
          filters={filters}
          search={search}
        />
      </div>

      {isGamePlayer && (
        <FilterSheet
          open={filterOpen}
          onClose={() => setFilterOpen(false)}
          filters={filters}
          onChange={setFilters}
          game={playerGame}
          isEsportsPlayer={isEsportsPlayer}
        />
      )}
    </AppLayout>
  );
}
