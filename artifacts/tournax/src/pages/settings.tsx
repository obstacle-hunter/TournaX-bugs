import { useState, useEffect, useRef } from "react";
import { useLocation, Link } from "wouter";
import { useTheme } from "next-themes";
import {
  useUpdateMyProfile, customFetch
} from "@workspace/api-client-react";
import { useAuth } from "@/contexts/useAuth";
import { useLanguage } from "@/contexts/LanguageContext";
import { AppLayout } from "@/components/layout/AppLayout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { useToast } from "@/hooks/use-toast";
import {
  LogOut, Flag, ShoppingBag, Gift, Link as LinkIcon,
  Copy, Check, ChevronRight, FileText,
  Scroll, CalendarCheck, Gamepad2, Coins, Trophy, UserPlus, CheckCircle2, Medal,
  Languages, Sun, Moon, Monitor,
  Flame, Zap, Clock, XCircle, ClipboardList, Upload, X, CheckCircle
} from "lucide-react";
import { cn } from "@/lib/utils";
import { isImageAvatar, resolveAvatarSrc } from "@/lib/host-avatars";
import { getFrameClass, getBadgeEmoji, getHandleColorClass } from "@/lib/cosmetics";
import { GoldCoinIcon } from "@/components/ui/Coins";

const COMPLAINT_TOPICS = [
  { id: "Withdrawal Issue", label: "Withdrawal Issue", icon: "💸" },
  { id: "Add Balance Issue", label: "Add Balance Issue", icon: "💳" },
  { id: "Bugs", label: "Bugs / Errors", icon: "🐛" },
  { id: "Host Issues", label: "Host Issues", icon: "🛡️" },
  { id: "Other", label: "Other", icon: "📋" },
];


type DailyTasksData = {
  inviteClaimed: boolean;
  loginClaimed: boolean;
  loginStreak: number;
  maxStreak: number;
  freeMatchesToday: number;
  freeMatchesClaimed: boolean;
  paidMatchesToday: number;
  paidMatchesClaimed: boolean;
  tournamentWinsToday: number;
  tournamentWinsClaimed: boolean;
};

function AvatarDisplay({ avatar, className }: { avatar?: string | null; className?: string }) {
  if (!avatar) return <div className={cn("flex items-center justify-center bg-secondary text-2xl", className)}>🎮</div>;
  if (isImageAvatar(avatar)) {
    return <img src={resolveAvatarSrc(avatar)} alt="avatar" className={cn("object-cover", className)} />;
  }
  return <div className={cn("flex items-center justify-center bg-secondary", className)}>{avatar}</div>;
}

const TASK_THEMES: Record<string, { gradient: string; iconBg: string; iconColor: string; bar: string; glow: string }> = {
  login:   { gradient: "from-cyan-500/10 to-blue-500/5",     iconBg: "bg-cyan-500/20",   iconColor: "text-cyan-500",   bar: "bg-cyan-400",   glow: "shadow-cyan-500/30" },
  free:    { gradient: "from-violet-500/10 to-purple-500/5", iconBg: "bg-violet-500/20", iconColor: "text-violet-500", bar: "bg-violet-400", glow: "shadow-violet-500/30" },
  paid:    { gradient: "from-amber-500/10 to-yellow-500/5",  iconBg: "bg-amber-500/20",  iconColor: "text-amber-500",  bar: "bg-amber-400",  glow: "shadow-amber-500/30" },
  win:     { gradient: "from-orange-500/10 to-red-500/5",    iconBg: "bg-orange-500/20", iconColor: "text-orange-500", bar: "bg-orange-400", glow: "shadow-orange-500/30" },
  invite:  { gradient: "from-pink-500/10 to-rose-500/5",     iconBg: "bg-pink-500/20",   iconColor: "text-pink-500",   bar: "bg-pink-400",   glow: "shadow-pink-500/30" },
};

function QuestTask({ icon: Icon, title, desc, progress, total, claimed, taskKey }: {
  icon: React.ComponentType<{ className?: string }>;
  title: string; desc: string;
  progress: number; total: number; claimed: boolean; taskKey: keyof typeof TASK_THEMES;
}) {
  const pct = Math.min(100, (progress / total) * 100);
  const theme = TASK_THEMES[taskKey] ?? TASK_THEMES.login;
  return (
    <div className={cn(
      "relative rounded-2xl p-4 border transition-all overflow-hidden",
      claimed
        ? "bg-gradient-to-r from-green-500/10 to-emerald-500/5 border-green-500/30"
        : `bg-gradient-to-r ${theme.gradient} border-border`
    )}>
      {claimed && (
        <div className="absolute top-2 right-2">
          <span className="text-[10px] font-bold bg-green-500/20 text-green-600 dark:text-green-400 px-2 py-0.5 rounded-full border border-green-500/30 flex items-center gap-1">
            <CheckCircle2 className="w-3 h-3" /> Done
          </span>
        </div>
      )}
      <div className="flex items-start gap-3">
        <div className={cn(
          "w-12 h-12 rounded-2xl flex items-center justify-center shrink-0 shadow-lg",
          claimed ? "bg-green-500/20 shadow-green-500/20" : `${theme.iconBg} ${theme.glow}`
        )}>
          {claimed
            ? <CheckCircle2 className="w-6 h-6 text-green-500 dark:text-green-400" />
            : <Icon className={cn("w-6 h-6", theme.iconColor)} />}
        </div>
        <div className="flex-1 min-w-0 pr-12">
          <p className={cn("text-sm font-bold leading-tight mb-0.5", claimed ? "text-green-600 dark:text-green-400 line-through decoration-green-500/50" : "text-foreground")}>{title}</p>
          <p className="text-[11px] text-muted-foreground leading-relaxed">{desc}</p>
        </div>
      </div>
      <div className="mt-3 space-y-2">
        <div className="h-2.5 bg-black/10 dark:bg-white/10 rounded-full overflow-hidden">
          <div
            className={cn("h-full rounded-full transition-all duration-700 ease-out", claimed ? "bg-green-500" : theme.bar)}
            style={{ width: `${claimed ? 100 : pct}%` }}
          />
        </div>
        <div className="flex items-center justify-between">
          <span className="text-[11px] text-muted-foreground font-medium">
            {claimed ? "Completed!" : `${progress} / ${total}`}
          </span>
        </div>
      </div>
    </div>
  );
}

function useMidnightCountdown() {
  const [timeLeft, setTimeLeft] = useState("");
  useEffect(() => {
    function update() {
      const now = new Date();
      const midnight = new Date(now);
      midnight.setHours(24, 0, 0, 0);
      const diff = midnight.getTime() - now.getTime();
      const h = Math.floor(diff / 3600000);
      const m = Math.floor((diff % 3600000) / 60000);
      const s = Math.floor((diff % 60000) / 1000);
      setTimeLeft(`${h.toString().padStart(2, "0")}:${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`);
    }
    update();
    const id = setInterval(update, 1000);
    return () => clearInterval(id);
  }, []);
  return timeLeft;
}

function SettingRow({ icon: Icon, iconBg, iconColor, label, onClick }: {
  icon: React.ComponentType<{ className?: string }>;
  iconBg: string; iconColor: string; label: string; onClick: () => void;
}) {
  return (
    <button className="flex items-center justify-between w-full px-4 py-3 hover:bg-secondary/40 transition-colors" onClick={onClick}>
      <div className="flex items-center gap-3">
        <div className={cn("w-9 h-9 rounded-xl flex items-center justify-center", iconBg)}>
          <Icon className={cn("w-4 h-4", iconColor)} />
        </div>
        <span className="text-sm font-medium">{label}</span>
      </div>
      <ChevronRight className="w-4 h-4 text-muted-foreground" />
    </button>
  );
}

function QuestDialog({ open, onClose, dailyTasks }: { open: boolean; onClose: () => void; dailyTasks: DailyTasksData | null }) {
  const streak = dailyTasks?.loginStreak ?? 0;
  const maxStreak = dailyTasks?.maxStreak ?? 0;
  const streakPct = Math.min(100, (streak / 15) * 100);
  const rainUnlocked = streak >= 15;

  const MILESTONE_DAYS = [1, 3, 7, 15];

  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-sm p-0 overflow-hidden flex flex-col max-h-[90vh]">
        <DialogHeader className="px-4 pt-4 pb-2 shrink-0">
          <DialogTitle className="flex items-center gap-2">
            <Flame className="w-4 h-4 text-orange-500" /> Daily Streak
          </DialogTitle>
        </DialogHeader>
        <div className="overflow-y-auto flex-1 px-4 pb-4 space-y-4">
          <div className="relative overflow-hidden rounded-2xl border border-orange-500/30 bg-gradient-to-br from-orange-950/50 via-amber-900/20 to-orange-950/50 p-5 text-center">
            <div className="absolute inset-0 bg-gradient-to-tr from-orange-500/8 via-amber-400/5 to-transparent pointer-events-none" />
            <div className="relative">
              <div className="w-16 h-16 rounded-2xl bg-orange-500/20 border border-orange-500/30 flex items-center justify-center mx-auto mb-3">
                <Flame className="w-8 h-8 text-orange-400" />
              </div>
              <p className="text-4xl font-black text-orange-300 leading-none">{streak}</p>
              <p className="text-sm text-orange-400/70 mt-1">day{streak !== 1 ? "s" : ""} in a row</p>
              {maxStreak > 0 && <p className="text-[11px] text-orange-500/50 mt-0.5">Best: {maxStreak} days</p>}
            </div>
          </div>

          <div>
            <div className="flex justify-between text-[11px] text-muted-foreground mb-1.5">
              <span>Progress to Rain effect</span>
              <span>{streak}/15 days</span>
            </div>
            <div className="h-3 bg-black/10 dark:bg-white/10 rounded-full overflow-hidden">
              <div
                className="h-full rounded-full bg-gradient-to-r from-orange-500 to-amber-400 transition-all duration-700"
                style={{ width: `${streakPct}%` }}
              />
            </div>
            <div className="flex justify-between mt-1">
              {MILESTONE_DAYS.map((d) => (
                <div key={d} className="flex flex-col items-center gap-0.5">
                  <div className={cn(
                    "w-2 h-2 rounded-full",
                    streak >= d ? "bg-orange-400" : "bg-white/10"
                  )} />
                  <span className={cn("text-[9px] font-semibold", streak >= d ? "text-orange-400" : "text-muted-foreground")}>{d}d</span>
                </div>
              ))}
            </div>
          </div>

          <div className={cn(
            "rounded-2xl border p-4 flex items-center gap-3",
            rainUnlocked
              ? "border-blue-500/40 bg-blue-950/30"
              : "border-border bg-secondary/30"
          )}>
            <div className={cn(
              "w-12 h-12 rounded-xl flex items-center justify-center text-2xl shrink-0",
              rainUnlocked ? "bg-blue-500/20" : "bg-secondary/60"
            )}>
              🌧️
            </div>
            <div className="flex-1 min-w-0">
              <p className="font-bold text-sm">Rain Effect</p>
              <p className="text-[11px] text-muted-foreground">Login for 15 days in a row</p>
              {rainUnlocked
                ? <span className="text-[10px] font-bold text-blue-400 flex items-center gap-1 mt-0.5"><CheckCircle2 className="w-3 h-3" /> Unlocked — check your store!</span>
                : <span className="text-[10px] text-orange-400 mt-0.5 block">{15 - streak} more day{15 - streak !== 1 ? "s" : ""} to go</span>
              }
            </div>
          </div>

          <div className="bg-secondary/30 rounded-xl px-3 py-2.5 text-[11px] text-muted-foreground leading-relaxed">
            Log in every day to keep your streak alive. Missing a day resets it to 0. More rewards coming soon!
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function ReferralDialog({ open, onClose, referralStats, codeCopied, linkCopied, onCopyCode, onShareLink }: {
  open: boolean; onClose: () => void;
  referralStats: any; codeCopied: boolean; linkCopied: boolean;
  onCopyCode: () => void; onShareLink: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-sm p-0 overflow-hidden flex flex-col max-h-[90vh]">
        <DialogHeader className="px-4 pt-4 pb-2 shrink-0">
          <DialogTitle className="flex items-center gap-2"><Gift className="w-4 h-4 text-primary" /> Referral</DialogTitle>
        </DialogHeader>
        <div className="overflow-y-auto flex-1 px-4 pb-4 space-y-4">
          {referralStats?.bonusActive && (
            <span className="inline-flex text-[10px] font-semibold bg-green-500/20 text-green-400 border border-green-500/30 rounded-full px-2 py-0.5">
              +1 bonus active
            </span>
          )}
          <div className="space-y-1.5">
            <p className="text-xs text-muted-foreground">Your referral code</p>
            <div className="flex items-center gap-2">
              <div className="flex-1 bg-secondary/60 rounded-xl px-3 py-2 font-mono text-sm font-semibold tracking-wider text-primary">
                {referralStats?.myCode ?? "Loading..."}
              </div>
              <Button variant="outline" size="icon" className="h-9 w-9 shrink-0" onClick={onCopyCode} disabled={!referralStats?.myCode}>
                {codeCopied ? <Check className="w-3.5 h-3.5 text-green-400" /> : <Copy className="w-3.5 h-3.5" />}
              </Button>
            </div>
            <Button variant="outline" size="sm" className="w-full gap-2 mt-1" onClick={onShareLink} disabled={!referralStats?.myCode}>
              {linkCopied ? <Check className="w-3.5 h-3.5 text-green-400" /> : <LinkIcon className="w-3.5 h-3.5" />}
              {linkCopied ? "Copied!" : "Share Referral"}
            </Button>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div className="bg-secondary/50 rounded-xl p-2.5 text-center">
              <div className="font-bold text-base">{referralStats?.totalReferrals ?? 0}</div>
              <div className="text-[10px] text-muted-foreground">Total</div>
            </div>
            <div className="bg-secondary/50 rounded-xl p-2.5 text-center">
              <div className="font-bold text-base text-green-400">{referralStats?.completedReferrals ?? 0}</div>
              <div className="text-[10px] text-muted-foreground">Completed</div>
            </div>
            <div className="bg-secondary/50 rounded-xl p-2.5 text-center">
              <div className="font-bold text-base text-yellow-400">{referralStats?.pendingReferrals ?? 0}</div>
              <div className="text-[10px] text-muted-foreground">Pending</div>
            </div>
          </div>
          {referralStats?.bonusActive && referralStats?.bonusUntil && (
            <div className="bg-green-500/10 border border-green-500/25 rounded-xl px-3 py-2 text-xs text-green-400">
              🎁 +1 Store Token bonus on Win 3 Matches task active until {referralStats.bonusUntil}
            </div>
          )}
          <div className="bg-secondary/40 rounded-xl px-3 py-2 space-y-1">
            <p className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wide">How it works</p>
            <p className="text-xs text-muted-foreground">Share your code → Friend registers → Friend plays 5 paid matches → They get <span className="text-primary font-semibold">5 Store Tokens</span> and you get <span className="text-primary font-semibold">3 Store Tokens</span></p>
          </div>
          {referralStats?.usedCode && !referralStats?.myReferralCompleted && (
            <div className="bg-secondary/40 rounded-xl px-3 py-2 text-xs text-muted-foreground">
              Referral in progress — play {Math.max(0, 5 - (referralStats?.paidMatchesPlayed ?? 0))} more paid match{Math.max(0, 5 - (referralStats?.paidMatchesPlayed ?? 0)) !== 1 ? "es" : ""} to unlock your Store Tokens.
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

function EsportsDialog({ open, onClose, user, squad, refreshUser }: {
  open: boolean; onClose: () => void; user: any; squad: any[]; refreshUser: () => Promise<void>;
}) {
  const { toast } = useToast();
  const [, navigate] = useLocation();
  const { mutateAsync: updateProfile, isPending } = useUpdateMyProfile();
  const isEsports = Boolean(user?.isEsportsPlayer);
  const hasGame = Boolean(user?.game);
  const squadForGame = (squad ?? []).filter((m: any) => m.game === user?.game);
  const hasEnoughSquad = squadForGame.length >= 4;
  const canActivate = hasGame && hasEnoughSquad;

  const requirements = [
    {
      label: "Select your primary game",
      met: hasGame,
      detail: hasGame ? user.game : "Go to profile → Edit to choose a game",
    },
    {
      label: "Add 4+ squad members for your game",
      met: hasEnoughSquad,
      detail: hasEnoughSquad
        ? `${squadForGame.length} member${squadForGame.length !== 1 ? "s" : ""} for ${user?.game}`
        : `${squadForGame.length}/4 for ${user?.game || "your game"} — add on profile page`,
    },
  ];

  const handleToggle = async () => {
    try {
      await updateProfile({ data: { isEsportsPlayer: !isEsports } as any });
      await refreshUser();
      toast({ title: isEsports ? "Esports mode disabled" : "🏆 Esports Player activated!" });
      onClose();
    } catch (err: any) {
      toast({ title: "Error", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Medal className="w-4 h-4 text-yellow-400" /> Esports Player
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            Unlock the Esports tournament category — exclusive competitive matches for full-squad players.
          </p>

          <div className={cn("rounded-xl p-3 border", isEsports ? "bg-yellow-500/10 border-yellow-500/30" : "bg-secondary/50 border-border")}>
            <div className="flex items-center justify-between">
              <div>
                <p className={cn("font-semibold text-sm", isEsports ? "text-yellow-400" : "text-foreground")}>
                  {isEsports ? "Active — Esports Player" : "Not activated"}
                </p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  {isEsports ? `Game: ${user?.game}` : "Complete requirements below to activate"}
                </p>
              </div>
              <div className={cn("w-11 h-6 rounded-full transition-all relative shrink-0", isEsports ? "bg-yellow-500" : "bg-border")}>
                <div className={cn("absolute top-1 w-4 h-4 rounded-full bg-white transition-all", isEsports ? "left-6" : "left-1")} />
              </div>
            </div>
          </div>

          {!isEsports && (
            <div className="space-y-2">
              <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">Requirements</p>
              {requirements.map((req, i) => (
                <div key={i} className={cn(
                  "flex items-start gap-3 rounded-xl px-3 py-2.5 border",
                  req.met
                    ? "bg-green-500/10 border-green-500/25"
                    : "bg-secondary/50 border-border"
                )}>
                  {req.met
                    ? <CheckCircle2 className="w-4 h-4 text-green-500 mt-0.5 shrink-0" />
                    : <XCircle className="w-4 h-4 text-muted-foreground mt-0.5 shrink-0" />}
                  <div className="min-w-0">
                    <p className={cn("text-xs font-semibold leading-tight", req.met ? "text-green-400" : "text-foreground")}>
                      {req.label}
                    </p>
                    <p className="text-[11px] text-muted-foreground mt-0.5 leading-snug">{req.detail}</p>
                  </div>
                </div>
              ))}

              {!canActivate && (
                <button
                  onClick={() => { onClose(); navigate("/profile"); }}
                  className="w-full text-xs text-primary font-semibold py-2 rounded-xl border border-primary/25 bg-primary/5 hover:bg-primary/10 transition-colors"
                >
                  Go to Profile to complete requirements →
                </button>
              )}
            </div>
          )}

          <Button
            className="w-full"
            variant={isEsports ? "destructive" : "default"}
            onClick={handleToggle}
            disabled={isPending || (!isEsports && !canActivate)}
          >
            {isPending ? "Saving..." : isEsports ? "Disable Esports Mode" : "Activate Esports Player"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}


function TermsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-sm p-0 overflow-hidden flex flex-col max-h-[90vh]">
        <DialogHeader className="px-4 pt-4 pb-2 shrink-0">
          <DialogTitle className="flex items-center gap-2"><Scroll className="w-4 h-4" /> Terms & Policies</DialogTitle>
        </DialogHeader>
        <div className="overflow-y-auto flex-1 px-4 pb-4 space-y-3 text-xs text-muted-foreground leading-relaxed">
          <p className="font-semibold text-foreground">1. Eligibility</p>
          <p>You must be 18 years or older to participate in paid tournaments. By using TournaX, you agree to these terms.</p>
          <p className="font-semibold text-foreground">2. Fair Play</p>
          <p>Cheating, hacking, or using unauthorized tools is strictly prohibited and will result in a permanent ban.</p>
          <p className="font-semibold text-foreground">3. Payments & Withdrawals</p>
          <p>All transactions are final. Withdrawals are processed within 24-48 hours. Minimum withdrawal is 10 Store Tokens.</p>
          <p className="font-semibold text-foreground">4. Disputes</p>
          <p>Raise a complaint through the app for any issues. Our team reviews all disputes within 48 hours.</p>
          <p className="font-semibold text-foreground">5. Privacy</p>
          <p>We collect only the data required to operate TournaX. We do not sell your personal information to third parties.</p>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function ComplaintDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { toast } = useToast();
  const [topic, setTopic] = useState("");
  const [description, setDescription] = useState("");
  const [hostHandle, setHostHandle] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const reset = () => { setTopic(""); setDescription(""); setHostHandle(""); };

  const handleSubmit = async () => {
    if (!topic || !description.trim()) { toast({ title: "Please select a topic and write a description", variant: "destructive" }); return; }
    if (topic === "Host Issues" && !hostHandle.trim()) { toast({ title: "Please enter the host's handle", variant: "destructive" }); return; }
    setIsSubmitting(true);
    try {
      await customFetch("/api/complaints", { method: "POST", body: JSON.stringify({ subject: topic, description: description.trim(), hostHandle: topic === "Host Issues" ? hostHandle.trim() : undefined }) });
      toast({ title: "Complaint submitted!", description: "Our team will review it shortly." });
      reset();
      onClose();
    } catch (err: any) {
      toast({ title: "Failed to submit", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) { reset(); onClose(); } }}>
      <DialogContent className="max-w-sm p-0 overflow-hidden flex flex-col max-h-[90vh]">
        <DialogHeader className="px-4 pt-4 pb-2 shrink-0">
          <DialogTitle className="flex items-center gap-2"><Flag className="w-4 h-4 text-destructive" /> Raise a Complaint</DialogTitle>
        </DialogHeader>
        <div className="overflow-y-auto flex-1 px-4 pb-4 space-y-4">
          <div className="space-y-2">
            <Label>Topic</Label>
            <div className="grid grid-cols-2 gap-2">
              {COMPLAINT_TOPICS.map((t) => (
                <button key={t.id} type="button" onClick={() => { setTopic(t.id); if (t.id !== "Host Issues") setHostHandle(""); }}
                  className={cn("flex items-center gap-2 px-3 py-2.5 rounded-xl border text-sm font-medium transition-all text-left", topic === t.id ? "border-destructive bg-destructive/10 text-destructive" : "border-border bg-secondary/50 text-muted-foreground hover:border-destructive/40")}>
                  <span>{t.icon}</span><span className="leading-tight">{t.label}</span>
                </button>
              ))}
            </div>
          </div>
          {topic === "Host Issues" && (
            <div className="space-y-1.5">
              <Label>Host Handle</Label>
              <Input placeholder="@handle" value={hostHandle} onChange={(e) => setHostHandle(e.target.value)} />
            </div>
          )}
          <div className="space-y-1.5">
            <Label>Description</Label>
            <Textarea placeholder="Describe your issue..." value={description} onChange={(e) => setDescription(e.target.value)} className="resize-none" rows={4} />
          </div>
          <Button className="w-full" variant="destructive" onClick={handleSubmit} disabled={isSubmitting || !topic || !description.trim()}>
            {isSubmitting ? "Submitting..." : "Submit Complaint"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function HostApplyDialog({ open, onClose, user }: { open: boolean; onClose: () => void; user: any }) {
  const { toast } = useToast();
  const [gameIgn, setGameIgn] = useState(user?.gameIgn || "");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [experience, setExperience] = useState("");
  const [previousHosting, setPreviousHosting] = useState("");
  const [proofImages, setProofImages] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [existingApp, setExistingApp] = useState<{ status: string; adminNotes?: string | null } | null | undefined>(undefined);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    customFetch<any>("/api/host-applications/my").then(setExistingApp).catch(() => setExistingApp(null));
  }, [open]);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    toast({ title: "Upload locked", description: "Image uploads are currently disabled.", variant: "destructive" });
    return;
    setUploading(true);
    try {
      const paths: string[] = [];
      for (const file of files) {
        void file;
      }
      setProofImages(prev => [...prev, ...paths]);
      toast({ title: `${paths.length} image(s) uploaded` });
    } catch {
      toast({ title: "Upload failed", variant: "destructive" });
    }
    setUploading(false);
    if (fileRef.current) fileRef.current.value = "";
  };

  const handleSubmit = async () => {
    if (!experience.trim()) { toast({ title: "Please describe your hosting experience", variant: "destructive" }); return; }
    setSubmitting(true);
    try {
      await customFetch("/api/host-applications", { method: "POST", body: JSON.stringify({ gameIgn: gameIgn.trim(), phoneNumber: phoneNumber.trim(), experience: experience.trim(), previousHosting: previousHosting.trim(), proofImages }) });
      toast({ title: "Application submitted!", description: "Admin will review your application and contact you." });
      onClose();
    } catch (err: any) {
      toast({ title: "Error", description: err?.data?.error || "Could not submit application", variant: "destructive" });
    }
    setSubmitting(false);
  };

  return (
    <Dialog open={open} onOpenChange={(v) => { if (!v) onClose(); }}>
      <DialogContent className="max-w-sm max-h-[85vh] flex flex-col">
        <DialogHeader className="shrink-0">
          <DialogTitle className="flex items-center gap-2"><ClipboardList className="w-4 h-4 text-primary" /> Apply for Host</DialogTitle>
        </DialogHeader>
        <div className="overflow-y-auto flex-1 space-y-4 pr-0.5">
          {existingApp === undefined ? (
            <div className="space-y-3">{[1, 2, 3].map(i => <div key={i} className="h-10 bg-secondary/60 rounded-xl animate-pulse" />)}</div>
          ) : existingApp?.status === "pending" ? (
            <div className="flex flex-col items-center gap-3 py-6 text-center">
              <Clock className="w-10 h-10 text-yellow-400" />
              <p className="font-bold">Application Under Review</p>
              <p className="text-sm text-muted-foreground">Your application has been submitted and is being reviewed by the admin. You will be notified of the decision.</p>
            </div>
          ) : existingApp?.status === "approved" ? (
            <div className="flex flex-col items-center gap-3 py-6 text-center">
              <CheckCircle className="w-10 h-10 text-green-400" />
              <p className="font-bold text-green-400">Application Approved!</p>
              <p className="text-sm text-muted-foreground">Your host application was approved. Refresh the app to see your new host role.</p>
            </div>
          ) : (
            <>
              {existingApp?.status === "rejected" && (
                <div className="bg-destructive/10 border border-destructive/20 rounded-xl p-3 flex items-start gap-2">
                  <XCircle className="w-4 h-4 text-destructive shrink-0 mt-0.5" />
                  <div>
                    <p className="text-xs font-semibold text-destructive">Previous application was rejected</p>
                    {existingApp.adminNotes && <p className="text-xs text-muted-foreground mt-0.5">{existingApp.adminNotes}</p>}
                    <p className="text-xs text-muted-foreground mt-1">You can submit a new application below.</p>
                  </div>
                </div>
              )}
              <div className="space-y-1.5">
                <Label className="text-xs">Handle</Label>
                <Input value={user?.handle || ""} disabled className="bg-secondary/60 text-muted-foreground text-sm" />
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs">Name</Label>
                <Input value={user?.name || ""} disabled className="bg-secondary/60 text-muted-foreground text-sm" />
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs">In-Game Name (IGN)</Label>
                <Input placeholder="Your in-game name" value={gameIgn} onChange={e => setGameIgn(e.target.value)} className="text-sm" />
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs">Phone Number</Label>
                <Input placeholder="Your contact number" value={phoneNumber} onChange={e => setPhoneNumber(e.target.value)} type="tel" className="text-sm" />
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs">Hosting Experience <span className="text-destructive">*</span></Label>
                <Textarea placeholder="Describe your hosting experience, how long you've been hosting, what games you host, your hosting style, etc." value={experience} onChange={e => setExperience(e.target.value)} rows={4} className="resize-none text-sm" maxLength={1000} />
                <p className="text-[10px] text-muted-foreground text-right">{experience.length}/1000</p>
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs">Previous Hosting (other apps/groups) <span className="text-muted-foreground font-normal">(optional)</span></Label>
                <Textarea placeholder="Have you hosted in other apps, Discord servers, or groups? Mention them here." value={previousHosting} onChange={e => setPreviousHosting(e.target.value)} rows={3} className="resize-none text-sm" maxLength={500} />
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs">Proof Images <span className="text-muted-foreground font-normal">(optional, max 5)</span></Label>
                <p className="text-[10px] text-muted-foreground">Upload screenshots of previous hosted rooms, results, or any proof of hosting experience.</p>
                <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" multiple className="hidden" onChange={handleFileUpload} />
                {proofImages.length > 0 && (
                  <div className="flex gap-2 flex-wrap">
                    {proofImages.map((img, i) => (
                      <div key={i} className="relative w-16 h-16">
                        <img src={`/api${img}`} alt={`proof-${i + 1}`} className="w-full h-full object-cover rounded-xl border border-border" />
                        <button onClick={() => setProofImages(prev => prev.filter((_, j) => j !== i))} className="absolute -top-1 -right-1 w-4 h-4 bg-destructive rounded-full flex items-center justify-center">
                          <X className="w-2.5 h-2.5 text-white" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
                {proofImages.length < 5 && (
                  <Button type="button" variant="outline" size="sm" className="w-full text-xs gap-1.5" onClick={() => fileRef.current?.click()} disabled={uploading}>
                    <Upload className="w-3.5 h-3.5" /> {uploading ? "Uploading..." : "Upload Images"}
                  </Button>
                )}
              </div>
              <Button className="w-full" onClick={handleSubmit} disabled={submitting || !experience.trim()}>
                {submitting ? "Submitting..." : "Submit Application"}
              </Button>
            </>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

export default function SettingsPage() {
  const { user, logout, refreshUser } = useAuth();
  const [, navigate] = useLocation();
  const { language, setLanguage } = useLanguage();
  const { theme, setTheme } = useTheme();

  const [questOpen, setQuestOpen] = useState(false);
  const [referralOpen, setReferralOpen] = useState(false);
  const [esportsOpen, setEsportsOpen] = useState(false);
  const [termsOpen, setTermsOpen] = useState(false);
  const [complaintOpen, setComplaintOpen] = useState(false);
  const [languageOpen, setLanguageOpen] = useState(false);
  const [themeOpen, setThemeOpen] = useState(false);
  const [applyOpen, setApplyOpen] = useState(false);

  const [referralStats, setReferralStats] = useState<any>(null);
  const [codeCopied, setCodeCopied] = useState(false);
  const [linkCopied, setLinkCopied] = useState(false);
  const [dailyTasks, setDailyTasks] = useState<DailyTasksData | null>(null);
  const [squad, setSquad] = useState<any[]>([]);

  useEffect(() => {
    if (user?.role === "player") {
      customFetch<any>("/api/referral/stats").then(setReferralStats).catch(() => {});
      customFetch<DailyTasksData>("/api/auth/daily-tasks").then(setDailyTasks).catch(() => {});
      customFetch<any[]>("/api/users/me/squad").then(setSquad).catch(() => {});
    }
  }, [user?.id]);

  const handleCopyCode = () => {
    if (referralStats?.myCode) {
      navigator.clipboard.writeText(referralStats.myCode);
      setCodeCopied(true);
      setTimeout(() => setCodeCopied(false), 2000);
    }
  };

  const handleShareLink = async () => {
    if (referralStats?.myCode) {
      const link = `${window.location.origin}/auth?ref=${referralStats.myCode}`;
      const name = user?.name ?? "A friend";
      const message = `${name} has invited you to TournaX! 🎮\n\nJoin real-money gaming tournaments and win real rewards — BGMI, Free Fire, Valorant & more!\n\nUse my referral code when signing up:\n🎟️ *${referralStats.myCode}*\nSign up here 👉 ${link}\n\nLet's compete together! 🏆🔥`;
      if (navigator.share) { try { await navigator.share({ title: "Join TournaX!", text: message }); return; } catch {} }
      try { await navigator.clipboard.writeText(message); } catch {
        const ta = document.createElement("textarea");
        ta.value = message; ta.style.position = "fixed"; ta.style.opacity = "0";
        document.body.appendChild(ta); ta.focus(); ta.select();
        document.execCommand("copy"); document.body.removeChild(ta);
      }
      setLinkCopied(true);
      setTimeout(() => setLinkCopied(false), 2500);
    }
  };

  const handleLogout = async () => { await logout(); navigate("/auth"); };

  if (!user) return null;

  const ownedFrame = getFrameClass((user as any).equippedFrame);
  const ownedBadge = getBadgeEmoji((user as any).equippedBadge);
  const ownedColor = getHandleColorClass((user as any).equippedHandleColor);
  const coins = user.silverCoins ?? 0;
  const streak = dailyTasks?.loginStreak ?? 0;
  const referralTotal = referralStats?.totalReferrals ?? 0;
  const referralDone = referralStats?.completedReferrals ?? 0;

  return (
    <AppLayout showBack backHref="/profile" title="Settings">
      <div className="space-y-4 pb-6">
        <div className="relative overflow-hidden rounded-3xl border border-violet-500/20 bg-gradient-to-br from-[#0d0118] via-[#100a1f] to-[#060612]">
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(139,92,246,0.20),transparent_60%)]" />
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_bottom_left,rgba(59,130,246,0.14),transparent_60%)]" />
          <div className="relative p-5">
            <div className="flex items-start gap-4">
              <div className="relative">
                <AvatarDisplay avatar={user.avatar} className={cn("w-16 h-16 rounded-2xl text-2xl shrink-0 shadow-[0_0_20px_4px_rgba(139,92,246,0.25)]", ownedFrame)} />
                {ownedBadge && <div className="absolute -bottom-2 -right-2 w-7 h-7 rounded-full bg-black/70 border border-white/10 flex items-center justify-center text-sm">{ownedBadge}</div>}
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-lg font-black text-white truncate">{user.name || "Player"}</span>
                  <span className="text-[10px] font-bold uppercase tracking-widest text-violet-300 bg-violet-500/10 border border-violet-500/20 px-2 py-0.5 rounded-full">{user.role}</span>
                </div>
                <p className={cn("text-sm font-semibold truncate mt-0.5", ownedColor ?? "text-muted-foreground")}>@{user.handle || user.email}</p>
                <p className="text-xs text-white/45 truncate">{user.email}</p>
              </div>
            </div>
            <div className="mt-4 grid grid-cols-3 gap-2">
              <div className="rounded-2xl bg-white/5 border border-white/10 p-3">
                <p className="text-[10px] text-white/40 uppercase tracking-widest">Coins</p>
                <div className="mt-2 flex items-center gap-1.5"><GoldCoinIcon size="sm" /><span className="font-black text-white">{coins}</span></div>
              </div>
              <div className="rounded-2xl bg-white/5 border border-white/10 p-3">
                <p className="text-[10px] text-white/40 uppercase tracking-widest">Streak</p>
                <div className="mt-2 flex items-center gap-1.5"><Flame className="w-3.5 h-3.5 text-orange-400" /><span className="font-black text-white">{streak}</span></div>
              </div>
              <div className="rounded-2xl bg-white/5 border border-white/10 p-3">
                <p className="text-[10px] text-white/40 uppercase tracking-widest">Referrals</p>
                <div className="mt-2 flex items-center gap-1.5"><Gift className="w-3.5 h-3.5 text-emerald-400" /><span className="font-black text-white">{referralDone}/{referralTotal}</span></div>
              </div>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          {user.role === "player" && (
            <>
              <button className="rounded-2xl border border-border bg-card/80 p-4 text-left hover:border-orange-500/30 hover:bg-orange-500/5 transition-all" onClick={() => setQuestOpen(true)}>
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-bold">Daily Streak</div>
                    <div className="text-[11px] text-muted-foreground">Check-in rewards</div>
                  </div>
                  <div className="w-10 h-10 rounded-xl bg-orange-500/15 flex items-center justify-center"><Flame className="w-5 h-5 text-orange-400" /></div>
                </div>
              </button>
              <button className="rounded-2xl border border-border bg-card/80 p-4 text-left hover:border-emerald-500/30 hover:bg-emerald-500/5 transition-all" onClick={() => setReferralOpen(true)}>
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-bold">Referral</div>
                    <div className="text-[11px] text-muted-foreground">Earn store tokens</div>
                  </div>
                  <div className="w-10 h-10 rounded-xl bg-emerald-500/15 flex items-center justify-center"><Gift className="w-5 h-5 text-emerald-400" /></div>
                </div>
              </button>
              <button className="rounded-2xl border border-border bg-card/80 p-4 text-left hover:border-yellow-500/30 hover:bg-yellow-500/5 transition-all" onClick={() => setEsportsOpen(true)}>
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-bold">Esports Player</div>
                    <div className="text-[11px] text-muted-foreground">Competitive access</div>
                  </div>
                  <div className="w-10 h-10 rounded-xl bg-yellow-500/15 flex items-center justify-center"><Medal className="w-5 h-5 text-yellow-400" /></div>
                </div>
              </button>
              <button className="rounded-2xl border border-border bg-card/80 p-4 text-left hover:border-primary/30 hover:bg-primary/5 transition-all" onClick={() => setApplyOpen(true)}>
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-bold">Apply Host</div>
                    <div className="text-[11px] text-muted-foreground">Become a host</div>
                  </div>
                  <div className="w-10 h-10 rounded-xl bg-primary/15 flex items-center justify-center"><ClipboardList className="w-5 h-5 text-primary" /></div>
                </div>
              </button>
            </>
          )}
          {(user.role === "player" || user.role === "host") && (
            <Link href="/store">
              <button className="rounded-2xl border border-border bg-card/80 p-4 text-left hover:border-violet-500/30 hover:bg-violet-500/5 transition-all w-full h-full">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-bold">Store</div>
                    <div className="text-[11px] text-muted-foreground">Cosmetics & tokens</div>
                  </div>
                  <div className="w-10 h-10 rounded-xl bg-violet-500/15 flex items-center justify-center"><ShoppingBag className="w-5 h-5 text-violet-400" /></div>
                </div>
              </button>
            </Link>
          )}
          <button className="rounded-2xl border border-border bg-card/80 p-4 text-left hover:border-blue-500/30 hover:bg-blue-500/5 transition-all" onClick={() => setLanguageOpen(true)}>
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-bold">Language</div>
                <div className="text-[11px] text-muted-foreground">{language === "hi" ? "हिंदी" : "English"}</div>
              </div>
              <div className="w-10 h-10 rounded-xl bg-blue-500/15 flex items-center justify-center"><Languages className="w-5 h-5 text-blue-400" /></div>
            </div>
          </button>
          <button className="rounded-2xl border border-border bg-card/80 p-4 text-left hover:border-violet-500/30 hover:bg-violet-500/5 transition-all" onClick={() => setThemeOpen(true)}>
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-bold">Theme</div>
                <div className="text-[11px] text-muted-foreground capitalize">{theme === "system" ? "System" : theme}</div>
              </div>
              <div className="w-10 h-10 rounded-xl bg-violet-500/15 flex items-center justify-center">{theme === "light" ? <Sun className="w-5 h-5 text-violet-400" /> : theme === "dark" ? <Moon className="w-5 h-5 text-violet-400" /> : <Monitor className="w-5 h-5 text-violet-400" />}</div>
            </div>
          </button>
          <button className="rounded-2xl border border-border bg-card/80 p-4 text-left hover:border-red-500/30 hover:bg-red-500/5 transition-all" onClick={() => setComplaintOpen(true)}>
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-bold">Complaint</div>
                <div className="text-[11px] text-muted-foreground">Raise an issue</div>
              </div>
              <div className="w-10 h-10 rounded-xl bg-red-500/15 flex items-center justify-center"><Flag className="w-5 h-5 text-red-400" /></div>
            </div>
          </button>
          <button className="rounded-2xl border border-border bg-card/80 p-4 text-left hover:border-primary/30 hover:bg-primary/5 transition-all" onClick={() => setTermsOpen(true)}>
            <div className="flex items-center justify-between gap-3">
              <div>
                <div className="text-sm font-bold">Terms</div>
                <div className="text-[11px] text-muted-foreground">Policies & rules</div>
              </div>
              <div className="w-10 h-10 rounded-xl bg-primary/15 flex items-center justify-center"><FileText className="w-5 h-5 text-primary" /></div>
            </div>
          </button>
        </div>

        <button className="w-full rounded-2xl border border-destructive/20 bg-destructive/5 px-4 py-3 flex items-center justify-between hover:bg-destructive/10 transition-colors" onClick={handleLogout}>
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-destructive/15 flex items-center justify-center"><LogOut className="w-5 h-5 text-destructive" /></div>
            <div className="text-left">
              <div className="text-sm font-bold text-destructive">Log Out</div>
              <div className="text-[11px] text-muted-foreground">Exit your account</div>
            </div>
          </div>
          <ChevronRight className="w-4 h-4 text-muted-foreground" />
        </button>

        <p className="text-center text-[10px] text-muted-foreground/50">TournaX v2.1 · All rights reserved</p>
      </div>

      <QuestDialog open={questOpen} onClose={() => setQuestOpen(false)} dailyTasks={dailyTasks} />
      <ReferralDialog
        open={referralOpen} onClose={() => setReferralOpen(false)}
        referralStats={referralStats} codeCopied={codeCopied} linkCopied={linkCopied}
        onCopyCode={handleCopyCode} onShareLink={handleShareLink}
      />
      <EsportsDialog open={esportsOpen} onClose={() => setEsportsOpen(false)} user={user} squad={squad} refreshUser={refreshUser} />
      <TermsDialog open={termsOpen} onClose={() => setTermsOpen(false)} />
      <ComplaintDialog open={complaintOpen} onClose={() => setComplaintOpen(false)} />
      <HostApplyDialog open={applyOpen} onClose={() => setApplyOpen(false)} user={user} />
      <Dialog open={themeOpen} onOpenChange={setThemeOpen}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Monitor className="w-4 h-4 text-violet-400" />
              Theme / थीम
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <p className="text-xs text-muted-foreground">Choose how TournaX looks. System default follows your device settings.</p>
            {[
              { value: "system", label: "System Default", sub: "Follows your device setting", Icon: Monitor },
              { value: "light", label: "Light", sub: "Always light mode", Icon: Sun },
              { value: "dark", label: "Dark", sub: "Always dark mode", Icon: Moon },
            ].map(({ value, label, sub, Icon }) => (
              <button
                key={value}
                onClick={() => { setTheme(value); setThemeOpen(false); }}
                className={cn(
                  "w-full flex items-center gap-3 rounded-xl border px-4 py-3 transition-all text-left",
                  theme === value
                    ? "border-primary bg-primary/10"
                    : "border-border bg-secondary/40 hover:bg-secondary"
                )}
              >
                <div className={cn("w-8 h-8 rounded-lg flex items-center justify-center", theme === value ? "bg-primary/20" : "bg-secondary")}>
                  <Icon className={cn("w-4 h-4", theme === value ? "text-primary" : "text-muted-foreground")} />
                </div>
                <div className="flex-1">
                  <p className={cn("font-semibold text-sm", theme === value ? "text-primary" : "")}>{label}</p>
                  <p className="text-[10px] text-muted-foreground">{sub}</p>
                </div>
                {theme === value && <Check className="w-4 h-4 text-primary" />}
              </button>
            ))}
          </div>
        </DialogContent>
      </Dialog>

      <Dialog open={languageOpen} onOpenChange={setLanguageOpen}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Languages className="w-4 h-4 text-blue-400" />
              Language / भाषा
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <p className="text-xs text-muted-foreground">Choose your preferred language for the app interface.</p>
            {[
              { code: "en", label: "English", sub: "English Interface" },
              { code: "hi", label: "हिंदी", sub: "Hindi Interface" },
            ].map(({ code, label, sub }) => (
              <button
                key={code}
                onClick={() => { setLanguage(code as "en" | "hi"); setLanguageOpen(false); }}
                className={cn(
                  "w-full flex items-center justify-between px-4 py-3 rounded-xl border transition-all",
                  language === code
                    ? "border-primary bg-primary/10"
                    : "border-border bg-secondary/30 hover:border-primary/40"
                )}
              >
                <div className="text-left">
                  <p className={cn("font-semibold text-sm", language === code ? "text-primary" : "")}>{label}</p>
                  <p className="text-xs text-muted-foreground">{sub}</p>
                </div>
                {language === code && <Check className="w-4 h-4 text-primary" />}
              </button>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </AppLayout>
  );
}
