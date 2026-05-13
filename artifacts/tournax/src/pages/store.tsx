import { useState, useEffect, useCallback } from "react";
import { useAuth } from "@/contexts/useAuth";
import { AppLayout } from "@/components/layout/AppLayout";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { useToast } from "@/hooks/use-toast";
import { customFetch, useGetWallet } from "@workspace/api-client-react";
import { cn } from "@/lib/utils";
import { Check, Eye, Zap, Shield, Crown, Star, Sparkles, Lock } from "lucide-react";
import { isImageAvatar, resolveAvatarSrc } from "@/lib/host-avatars";
import { GoldCoinIcon } from "@/components/ui/Coins";

interface CosmeticItem {
  id: string;
  category: "frame" | "badge" | "handle_color" | "banner_animation";
  name: string;
  description: string;
  emoji: string;
  cost: number;
  cssValue: string;
}

interface StoreData {
  items: CosmeticItem[];
  owned: string[];
  isEarlyBird: boolean;
  equipped: {
    frame: string | null;
    badge: string | null;
    handle_color: string | null;
    banner_animation: string | null;
  };
}

type TabKey = "frames" | "badges" | "colors" | "banners";

function rarity(cost: number): { label: string; color: string; glow: string; border: string } {
  if (cost >= 175) return { label: "Legendary", color: "text-amber-400", glow: "shadow-[0_0_16px_2px_rgba(251,191,36,0.3)]", border: "border-amber-500/50" };
  if (cost >= 140) return { label: "Epic",      color: "text-purple-400", glow: "shadow-[0_0_14px_2px_rgba(168,85,247,0.3)]", border: "border-purple-500/50" };
  if (cost >= 90)  return { label: "Rare",      color: "text-blue-400",   glow: "shadow-[0_0_12px_2px_rgba(59,130,246,0.25)]", border: "border-blue-500/40" };
  return                  { label: "Common",    color: "text-slate-400",  glow: "", border: "border-border" };
}

function RarityBadge({ cost }: { cost: number }) {
  const r = rarity(cost);
  return (
    <span className={cn("text-[10px] font-bold tracking-wider uppercase px-1.5 py-0.5 rounded-md bg-black/40", r.color)}>
      {r.label}
    </span>
  );
}

function AvatarWithFrame({ avatar, frameClass, size = "lg" }: { avatar?: string | null; frameClass?: string; size?: "sm" | "lg" | "xl" }) {
  const dim = size === "xl" ? "w-20 h-20 text-4xl" : size === "lg" ? "w-14 h-14 text-3xl" : "w-10 h-10 text-xl";
  if (isImageAvatar(avatar)) {
    return <img src={resolveAvatarSrc(avatar!)} alt="avatar" className={cn(dim, "rounded-2xl object-cover", frameClass)} />;
  }
  return (
    <div className={cn(dim, "rounded-2xl bg-primary/20 flex items-center justify-center", frameClass)}>
      {avatar || "🎮"}
    </div>
  );
}

function bannerGradient(profileColor?: string | null, cssValue?: string | null) {
  const map: Record<string, string> = {
    firestorm:    "linear-gradient(135deg,#2a0703,#7f1d1d,#f97316,#facc15,#450a0a)",
    "star-night": "linear-gradient(135deg,#050816,#111827,#312e81,#581c87,#050816)",
    rainfall:     "linear-gradient(180deg,#0f1e2e 0%,#1a3347 50%,#0d2137 100%)",
    "night-stars":"linear-gradient(180deg,#020510 0%,#050d1f 40%,#07122b 100%)",
    "dragon-sky": "linear-gradient(180deg,#050816 0%,#0f172a 40%,#1e1b4b 100%)",
    "samurai-wave":"linear-gradient(180deg,#111827 0%,#1f2937 40%,#4c1d95 100%)",
    "neon-grid":  "linear-gradient(180deg,#020617 0%,#0f172a 100%)",
    vortex:       "radial-gradient(circle at center,#111827 0%,#020617 55%,#000 100%)",
    lightning:    "linear-gradient(180deg,#0f172a 0%,#111827 60%,#020617 100%)",
    aurora:       "linear-gradient(180deg,#020617 0%,#0f172a 45%,#1d4ed8 100%)",
    void:         "radial-gradient(circle at center,#000 0%,#111827 50%,#020617 100%)",
    synthwave:    "linear-gradient(180deg,#020617 0%,#1e1b4b 55%,#db2777 100%)",
  };
  if (cssValue && map[cssValue]) return map[cssValue];
  const colors: Record<string, string> = {
    blue:   "linear-gradient(135deg,#1e3a8a,#1d4ed8,#3b82f6)",
    red:    "linear-gradient(135deg,#7f1d1d,#dc2626,#ef4444)",
    orange: "linear-gradient(135deg,#7c2d12,#ea580c,#f97316)",
    green:  "linear-gradient(135deg,#14532d,#16a34a,#22c55e)",
    gold:   "linear-gradient(135deg,#713f12,#ca8a04,#eab308)",
    pink:   "linear-gradient(135deg,#831843,#db2777,#ec4899)",
    cyan:   "linear-gradient(135deg,#164e63,#0891b2,#06b6d4)",
    purple: "linear-gradient(135deg,#3b0764,#7c3aed,#8b5cf6)",
  };
  return colors[profileColor || ""] ?? "linear-gradient(135deg,#3b0764,#7c3aed,#06b6d4)";
}

/* ─── Preview Dialog ─────────────────────────────────────────────────── */
function PreviewDialog({
  item, userAvatar, userHandle, userName, userProfileColor,
  owned, equipped, balance, onBuy, onEquip, onUnequip, onClose,
}: {
  item: CosmeticItem;
  userAvatar?: string | null;
  userHandle?: string;
  userName?: string;
  userProfileColor?: string | null;
  owned: boolean;
  equipped: boolean;
  balance: number;
  onBuy: (id: string) => Promise<void>;
  onEquip: (id: string) => Promise<void>;
  onUnequip: (cat: string) => Promise<void>;
  onClose: () => void;
}) {
  const [loading, setLoading] = useState(false);
  const handle = userHandle ?? "yourhandle";
  const name   = userName   ?? "Player";
  const r = rarity(item.cost);

  const handleAction = async () => {
    setLoading(true);
    try {
      if (!owned)       await onBuy(item.id);
      else if (!equipped) await onEquip(item.id);
      else              await onUnequip(item.category);
      onClose();
    } finally { setLoading(false); }
  };

  return (
    <Dialog open onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-sm p-0 overflow-hidden border border-border bg-[#0d0d14]">
        {/* Header strip */}
        <div className="px-5 pt-5 pb-3 flex items-start justify-between gap-3">
          <div>
            <div className="font-bold text-base flex items-center gap-2">
              {item.emoji} {item.name}
            </div>
            <div className="flex items-center gap-2 mt-1">
              <RarityBadge cost={item.cost} />
              {owned && <span className="text-[10px] font-semibold text-green-400 uppercase tracking-wider">Owned</span>}
            </div>
          </div>
          <Eye className="w-4 h-4 text-muted-foreground mt-1 shrink-0" />
        </div>

        {/* Preview area */}
        <div className="mx-5 mb-4">
          {item.category === "banner_animation" ? (
            <div
              className={cn("profile-banner w-full h-36 rounded-2xl overflow-hidden border relative", r.border, `profile-banner-${item.cssValue}`)}
              style={{ backgroundImage: bannerGradient(userProfileColor, item.cssValue) }}
            >
              <div className="absolute inset-0 bg-gradient-to-t from-black/60 via-transparent to-transparent" />
              <div className="absolute left-4 bottom-4 z-10 flex items-center gap-3">
                <AvatarWithFrame avatar={userAvatar} size="sm" />
                <div>
                  <div className="font-bold text-sm text-white drop-shadow">{name}</div>
                  <div className="text-xs text-white/70">@{handle}</div>
                </div>
              </div>
            </div>
          ) : (
            <div className={cn("w-full rounded-2xl border bg-gradient-to-br from-white/5 to-transparent p-6 flex flex-col items-center gap-4", r.border)}>
              {item.category === "frame" && (
                <>
                  <AvatarWithFrame avatar={userAvatar} frameClass={item.cssValue} size="xl" />
                  <div className="text-center">
                    <div className="font-bold text-sm">{name}</div>
                    <div className="text-xs text-muted-foreground">@{handle}</div>
                  </div>
                </>
              )}
              {item.category === "badge" && (
                <>
                  <div className="w-20 h-20 rounded-3xl bg-black/40 border border-border flex items-center justify-center text-5xl">
                    {item.emoji}
                  </div>
                  <div className="text-center">
                    <div className="font-bold text-sm">{name} <span className="text-lg">{item.emoji}</span></div>
                    <div className="text-xs text-muted-foreground">@{handle}</div>
                  </div>
                </>
              )}
              {item.category === "handle_color" && (
                <>
                  <div className="w-20 h-20 rounded-3xl bg-black/40 border border-border flex items-center justify-center text-4xl">
                    {item.emoji}
                  </div>
                  <div className="text-center">
                    <div className="font-bold text-sm">{name}</div>
                    <div className={cn("text-base font-extrabold font-mono", item.cssValue)}>@{handle}</div>
                  </div>
                </>
              )}
            </div>
          )}
        </div>

        {/* Description */}
        <p className="text-xs text-muted-foreground px-5 pb-4 leading-relaxed">{item.description}</p>

        {/* Footer */}
        <div className="border-t border-border/60 px-5 py-4 flex items-center justify-between gap-3 bg-black/30">
          <div className="flex items-center gap-1.5">
            <GoldCoinIcon size="md" />
            <span className="font-bold text-lg">{item.cost}</span>
            <span className="text-xs text-muted-foreground ml-0.5">Store Tokens</span>
          </div>
          <Button
            size="sm"
            onClick={handleAction}
            disabled={loading || (!owned && balance < item.cost)}
            className={cn(
              "px-6 h-9 font-bold text-sm",
              equipped ? "bg-destructive/20 border border-destructive/40 text-destructive hover:bg-destructive/30" :
              owned    ? "bg-primary text-primary-foreground" :
                         "bg-gradient-to-r from-violet-600 to-blue-600 text-white hover:from-violet-500 hover:to-blue-500"
            )}
            variant="ghost"
          >
            {loading ? "..." : equipped ? "Unequip" : owned ? "✓ Equip" : !owned && balance < item.cost ? "Can't Afford" : "Buy Now"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/* ─── Banner Card ────────────────────────────────────────────────────── */
function BannerCard({
  item, owned, equipped, canAfford, userProfileColor, onAction, onPreview,
}: {
  item: CosmeticItem; owned: boolean; equipped: boolean; canAfford: boolean;
  userProfileColor?: string | null;
  onAction: () => Promise<void>;
  onPreview: () => void;
}) {
  const [loading, setLoading] = useState(false);
  const r = rarity(item.cost);

  return (
    <div
      id={`store-item-${item.id}`}
      className={cn(
        "rounded-2xl overflow-hidden border transition-all duration-200",
        equipped ? cn("border-primary/60 shadow-[0_0_16px_2px_rgba(139,92,246,0.25)]") : r.border,
        "hover:scale-[1.01]"
      )}
    >
      <button type="button" onClick={onPreview} className="w-full text-left">
        <div
          className={cn("profile-banner h-28 relative overflow-hidden", `profile-banner-${item.cssValue}`)}
          style={{ backgroundImage: bannerGradient(userProfileColor, item.cssValue) }}
        >
          <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/10 to-transparent" />
          <div className="absolute top-3 right-3 z-10 flex items-center gap-1.5">
            <RarityBadge cost={item.cost} />
            {equipped && (
              <span className="text-[10px] font-bold bg-primary/80 text-white px-1.5 py-0.5 rounded-md uppercase tracking-wider">
                Active
              </span>
            )}
          </div>
          <div className="absolute left-4 bottom-3 z-10">
            <div className="font-bold text-sm text-white drop-shadow flex items-center gap-1.5">
              {item.emoji} {item.name}
            </div>
            <div className="text-[11px] text-white/65 max-w-[220px] truncate">{item.description}</div>
          </div>
          <Eye className="absolute right-4 bottom-3 z-10 w-4 h-4 text-white/50" />
        </div>
      </button>
      <div className="flex items-center justify-between px-4 py-3 bg-[#0a0a12] border-t border-border/40">
        <div className="flex items-center gap-1.5">
          <GoldCoinIcon size="sm" />
          <span className="font-bold text-sm">{item.cost}</span>
          {owned && !equipped && <span className="text-[10px] font-semibold text-green-400 ml-1">Owned</span>}
        </div>
        <Button
          size="sm"
          variant="ghost"
          disabled={loading || (!owned && !canAfford)}
          className={cn(
            "h-7 px-4 text-xs font-bold",
            equipped ? "text-destructive border border-destructive/30 hover:bg-destructive/10" :
            owned    ? "bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30" :
            canAfford ? "bg-gradient-to-r from-violet-600 to-blue-600 text-white hover:from-violet-500 hover:to-blue-500" :
                        "opacity-40 cursor-not-allowed"
          )}
          onClick={async () => { setLoading(true); try { await onAction(); } finally { setLoading(false); } }}
        >
          {loading ? "..." : equipped ? "Unequip" : owned ? "Equip" : "Buy"}
        </Button>
      </div>
    </div>
  );
}

/* ─── Small Cosmetic Card (Frames / Badges / Colors) ─────────────────── */
function SmallCard({
  item, owned, equipped, canAfford, handle, onAction, onPreview,
}: {
  item: CosmeticItem; owned: boolean; equipped: boolean; canAfford: boolean;
  handle?: string;
  onAction: () => Promise<void>;
  onPreview: () => void;
}) {
  const [loading, setLoading] = useState(false);
  const r = rarity(item.cost);

  return (
    <div
      className={cn(
        "rounded-2xl border overflow-hidden transition-all duration-200 flex flex-col",
        equipped ? cn("border-primary/60", r.glow) : r.border,
        "bg-[#0a0a12] hover:border-white/20 hover:scale-[1.02]"
      )}
    >
      {/* Preview top area */}
      <button type="button" onClick={onPreview} className="flex-1 p-4 flex flex-col items-center gap-3 text-left w-full">
        {/* Visual preview */}
        <div className="relative">
          {item.category === "frame" && (
            <AvatarWithFrame avatar="🎮" frameClass={item.cssValue} size="lg" />
          )}
          {item.category === "badge" && (
            <div className="w-14 h-14 rounded-2xl bg-black/50 border border-border flex items-center justify-center text-3xl">
              {item.emoji}
            </div>
          )}
          {item.category === "handle_color" && (
            <div className="w-14 h-14 rounded-2xl bg-black/50 border border-border flex items-center justify-center text-3xl">
              {item.emoji}
            </div>
          )}
          {equipped && (
            <div className="absolute -bottom-1 -right-1 w-5 h-5 rounded-full bg-primary flex items-center justify-center">
              <Check className="w-3 h-3 text-white" />
            </div>
          )}
        </div>

        {/* Name + rarity */}
        <div className="text-center w-full">
          <div className="font-bold text-sm truncate">{item.name}</div>
          {item.category === "handle_color" && (
            <div className={cn("text-xs font-bold font-mono mt-0.5", item.cssValue)}>
              @{handle || "player"}
            </div>
          )}
          <div className="mt-1 flex items-center justify-center">
            <RarityBadge cost={item.cost} />
          </div>
        </div>
      </button>

      {/* Footer */}
      <div className="border-t border-border/40 px-3 py-2.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1">
          <GoldCoinIcon size="sm" />
          <span className="font-bold text-xs">{item.cost}</span>
        </div>
        <Button
          size="sm"
          variant="ghost"
          disabled={loading || (!owned && !canAfford)}
          className={cn(
            "h-6 px-3 text-[11px] font-bold",
            equipped ? "text-destructive border border-destructive/30 hover:bg-destructive/10" :
            owned    ? "bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30" :
            canAfford ? "bg-gradient-to-r from-violet-600 to-blue-600 text-white hover:from-violet-500 hover:to-blue-500" :
                        "opacity-40 cursor-not-allowed"
          )}
          onClick={async () => { setLoading(true); try { await onAction(); } finally { setLoading(false); } }}
        >
          {loading ? "…" : equipped ? "Off" : owned ? "Equip" : <><Lock className="w-2.5 h-2.5 mr-1" />Buy</>}
        </Button>
      </div>
    </div>
  );
}

/* ─── Tab Button ─────────────────────────────────────────────────────── */
const TABS: { key: TabKey; label: string; icon: React.ReactNode }[] = [
  { key: "frames",  label: "Frames",  icon: <Crown    className="w-4 h-4" /> },
  { key: "badges",  label: "Badges",  icon: <Star     className="w-4 h-4" /> },
  { key: "colors",  label: "Handle",  icon: <Zap      className="w-4 h-4" /> },
  { key: "banners", label: "Banners", icon: <Sparkles className="w-4 h-4" /> },
];

/* ─── Store Page ─────────────────────────────────────────────────────── */
export default function StorePage() {
  const { user, refreshUser } = useAuth();
  const { toast } = useToast();
  const { data: wallet } = useGetWallet();
  const [storeData, setStoreData] = useState<StoreData | null>(null);
  const [loading, setLoading] = useState(true);
  const [previewItem, setPreviewItem] = useState<CosmeticItem | null>(null);
  const [activeTab, setActiveTab] = useState<TabKey>(() => {
    if (typeof window !== "undefined" && sessionStorage.getItem("tournax_store_focus_item")) return "banners";
    return "frames";
  });

  const balance = wallet?.balance ?? 0;

  const fetchStore = useCallback(async () => {
    try {
      const data = await customFetch<StoreData>("/api/store/items");
      setStoreData(data);
    } catch {
      toast({ title: "Failed to load store", variant: "destructive" });
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => { fetchStore(); }, [fetchStore]);

  const handleBuy = async (itemId: string) => {
    try {
      const res = await customFetch<{ message: string }>(`/api/store/buy/${itemId}`, { method: "POST" });
      toast({ title: "Purchased!", description: res.message });
      await fetchStore();
    } catch (err: any) {
      toast({ title: "Purchase failed", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    }
  };

  const handleEquip = async (itemId: string) => {
    try {
      const res = await customFetch<{ message: string }>(`/api/store/equip/${itemId}`, { method: "POST" });
      toast({ title: "Equipped!", description: res.message });
      await fetchStore();
      await refreshUser();
    } catch (err: any) {
      toast({ title: "Failed to equip", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    }
  };

  const handleUnequip = async (category: string) => {
    try {
      await customFetch(`/api/store/unequip/${category}`, { method: "POST" });
      toast({ title: "Unequipped" });
      await fetchStore();
      await refreshUser();
    } catch (err: any) {
      toast({ title: "Failed", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    }
  };

  const makeAction = (item: CosmeticItem, owned: boolean, equipped: boolean) => async () => {
    if (!owned)       await handleBuy(item.id);
    else if (!equipped) await handleEquip(item.id);
    else              await handleUnequip(item.category);
  };

  const frames  = storeData?.items.filter(i => i.category === "frame") ?? [];
  const badges  = storeData?.items.filter(i => i.category === "badge") ?? [];
  const colors  = storeData?.items.filter(i => i.category === "handle_color") ?? [];
  const banners = storeData?.items.filter(i => i.category === "banner_animation") ?? [];

  const isHostOrAdmin = user?.role === "host" || user?.role === "admin";
  const isEarlyBird   = storeData?.isEarlyBird ?? false;
  const owned = (isHostOrAdmin || isEarlyBird)
    ? new Set(storeData?.items.map(i => i.id) ?? [])
    : new Set(storeData?.owned ?? []);
  const equipped = storeData?.equipped ?? { frame: null, badge: null, handle_color: null, banner_animation: null };

  const counts: Record<TabKey, number> = {
    frames:  frames.length,
    badges:  badges.length,
    colors:  colors.length,
    banners: banners.length,
  };

  useEffect(() => {
    if (!storeData) return;
    const focusItemId = sessionStorage.getItem("tournax_store_focus_item");
    if (!focusItemId) return;
    const item = storeData.items.find(i => i.id === focusItemId);
    sessionStorage.removeItem("tournax_store_focus_item");
    if (!item) return;
    const tabByCategory: Record<CosmeticItem["category"], TabKey> = {
      frame: "frames", badge: "badges", handle_color: "colors", banner_animation: "banners",
    };
    setActiveTab(tabByCategory[item.category]);
    window.setTimeout(() => {
      document.getElementById(`store-item-${item.id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
      setPreviewItem(item);
    }, 250);
  }, [storeData]);

  const equippedIs = (item: CosmeticItem) =>
    item.category === "frame"            ? equipped.frame === item.id :
    item.category === "badge"            ? equipped.badge === item.id :
    item.category === "banner_animation" ? equipped.banner_animation === item.cssValue :
                                           equipped.handle_color === item.id;

  return (
    <AppLayout title="Store">
      <div className="max-w-lg mx-auto px-4 pt-4 pb-28 space-y-5">

        {/* ── Hero Header ── */}
        <div className="relative rounded-3xl overflow-hidden border border-violet-500/20 bg-gradient-to-br from-[#0d0118] via-[#100a1f] to-[#060612]">
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(139,92,246,0.18),transparent_60%)]" />
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_bottom_left,rgba(59,130,246,0.12),transparent_60%)]" />
          <div className="relative px-5 py-5 flex items-center gap-4">
            <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-violet-600 to-blue-600 flex items-center justify-center shrink-0 shadow-[0_0_20px_4px_rgba(139,92,246,0.35)]">
              <Sparkles className="w-6 h-6 text-white" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="font-extrabold text-lg text-white tracking-tight">Cosmetics Store</div>
              <div className="text-xs text-white/50 mt-0.5 truncate">
                {isEarlyBird ? "🐣 Early Bird — all cosmetics are FREE!" :
                 isHostOrAdmin ? "All items unlocked for hosts & admins" :
                 "Customize your profile with rare cosmetics"}
              </div>
            </div>
            <div className="flex flex-col items-end gap-1 shrink-0">
              <div className="flex items-center gap-1.5 bg-black/50 border border-amber-500/30 rounded-xl px-3 py-2">
                <GoldCoinIcon size="md" />
                <span className="font-extrabold text-base text-amber-400">{balance.toFixed(0)}</span>
              </div>
              {storeData && (
                <span className="text-[10px] text-white/35">
                  {owned.size} / {storeData.items.length} owned
                </span>
              )}
            </div>
          </div>
        </div>

        {/* ── Tabs ── */}
        <div className="flex items-center gap-2 overflow-x-auto pb-1 scrollbar-none">
          {TABS.map(tab => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className={cn(
                "flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-bold whitespace-nowrap transition-all border shrink-0",
                activeTab === tab.key
                  ? "bg-gradient-to-r from-violet-600 to-blue-600 text-white border-transparent shadow-[0_0_12px_2px_rgba(139,92,246,0.35)]"
                  : "bg-white/5 border-border text-muted-foreground hover:text-foreground hover:border-white/20"
              )}
            >
              {tab.icon}
              {tab.label}
              <span className={cn(
                "text-[10px] font-extrabold px-1.5 py-0.5 rounded-md ml-0.5",
                activeTab === tab.key ? "bg-white/20 text-white" : "bg-white/8 text-muted-foreground"
              )}>
                {counts[tab.key]}
              </span>
            </button>
          ))}
        </div>

        {/* ── Content ── */}
        {loading ? (
          <div className="grid grid-cols-2 gap-3">
            {[1,2,3,4,5,6].map(i => (
              <div key={i} className="bg-white/5 border border-border rounded-2xl h-36 animate-pulse" />
            ))}
          </div>
        ) : (
          <>
            {/* Frames */}
            {activeTab === "frames" && (
              <>
                <p className="text-xs text-muted-foreground px-1">Avatar frames appear on your profile and match cards.</p>
                <div className="grid grid-cols-2 gap-3">
                  {frames.map(item => (
                    <SmallCard
                      key={item.id}
                      item={item}
                      owned={owned.has(item.id)}
                      equipped={equippedIs(item)}
                      canAfford={balance >= item.cost}
                      onAction={makeAction(item, owned.has(item.id), equippedIs(item))}
                      onPreview={() => setPreviewItem(item)}
                    />
                  ))}
                </div>
              </>
            )}

            {/* Badges */}
            {activeTab === "badges" && (
              <>
                <p className="text-xs text-muted-foreground px-1">Badges appear next to your name on profiles and leaderboards.</p>
                <div className="grid grid-cols-2 gap-3">
                  {badges.map(item => (
                    <SmallCard
                      key={item.id}
                      item={item}
                      owned={owned.has(item.id)}
                      equipped={equippedIs(item)}
                      canAfford={balance >= item.cost}
                      onAction={makeAction(item, owned.has(item.id), equippedIs(item))}
                      onPreview={() => setPreviewItem(item)}
                    />
                  ))}
                </div>
              </>
            )}

            {/* Colors */}
            {activeTab === "colors" && (
              <>
                <p className="text-xs text-muted-foreground px-1">Handle colors change how your @handle appears across TournaX.</p>
                <div className="grid grid-cols-2 gap-3">
                  {colors.map(item => (
                    <SmallCard
                      key={item.id}
                      item={item}
                      owned={owned.has(item.id)}
                      equipped={equippedIs(item)}
                      canAfford={balance >= item.cost}
                      handle={user?.handle}
                      onAction={makeAction(item, owned.has(item.id), equippedIs(item))}
                      onPreview={() => setPreviewItem(item)}
                    />
                  ))}
                </div>
              </>
            )}

            {/* Banners */}
            {activeTab === "banners" && (
              <>
                <p className="text-xs text-muted-foreground px-1">Banner animations play live behind your profile. Tap to preview.</p>
                <div className="space-y-3">
                  {banners.map(item => (
                    <BannerCard
                      key={item.id}
                      item={item}
                      owned={owned.has(item.id)}
                      equipped={equippedIs(item)}
                      canAfford={balance >= item.cost}
                      userProfileColor={(user as any)?.profileColor}
                      onAction={makeAction(item, owned.has(item.id), equippedIs(item))}
                      onPreview={() => setPreviewItem(item)}
                    />
                  ))}
                </div>
              </>
            )}
          </>
        )}

        {/* ── Owned summary strip ── */}
        {!loading && storeData && owned.size > 0 && (
          <div className="flex items-center gap-2.5 bg-white/4 border border-border/50 rounded-2xl px-4 py-3">
            <Shield className="w-4 h-4 text-primary shrink-0" />
            <div className="text-xs text-muted-foreground">
              <span className="font-semibold text-foreground">{owned.size}</span> item{owned.size !== 1 ? "s" : ""} owned ·{" "}
              Equipped:{" "}
              <span className="font-semibold text-foreground">
                {[equipped.frame && "Frame", equipped.badge && "Badge", equipped.handle_color && "Color", equipped.banner_animation && "Banner"]
                  .filter(Boolean).join(", ") || "none"}
              </span>
            </div>
          </div>
        )}
      </div>

      {previewItem && (
        <PreviewDialog
          item={previewItem}
          userAvatar={user?.avatar}
          userHandle={user?.handle}
          userName={user?.name}
          userProfileColor={(user as any)?.profileColor}
          owned={owned.has(previewItem.id)}
          equipped={equippedIs(previewItem)}
          balance={balance}
          onBuy={handleBuy}
          onEquip={handleEquip}
          onUnequip={handleUnequip}
          onClose={() => setPreviewItem(null)}
        />
      )}
    </AppLayout>
  );
}
