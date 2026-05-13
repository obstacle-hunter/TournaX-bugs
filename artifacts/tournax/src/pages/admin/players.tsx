import { useState, useEffect } from "react";
import { Search, Trash2, Bird } from "lucide-react";
import {
  useAdminListPlayers, useVerifyPlayer, useBanPlayer, useAdminAddBalance, customFetch
} from "@workspace/api-client-react";
import { AppLayout } from "@/components/layout/AppLayout";
import { GoldCoin } from "@/components/ui/Coins";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { useToast } from "@/hooks/use-toast";
import { cn } from "@/lib/utils";
import type { AdminPlayer } from "@workspace/api-client-react";

const STATUS_FILTERS = ["all", "pending", "verified", "banned"] as const;

function PlayerRow({ player, earlyBirdCount, earlyBirdLimit, onAction }: { player: AdminPlayer; earlyBirdCount: number; earlyBirdLimit: number; onAction: () => void }) {
  const { toast } = useToast();
  const { mutateAsync: verify } = useVerifyPlayer();
  const { mutateAsync: ban } = useBanPlayer();
  const deletePlayer = async ({ id }: { id: number }) => customFetch(`/api/admin/players/${id}`, { method: "DELETE" });
  const { mutateAsync: addBalance } = useAdminAddBalance();
  const [amount, setAmount] = useState("");
  const [balanceOpen, setBalanceOpen] = useState(false);
  const [balanceMode, setBalanceMode] = useState<"add" | "set">("add");
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [ebLoading, setEbLoading] = useState(false);

  const handleVerify = async () => {
    try {
      await verify({ id: player.id });
      toast({ title: "Player verified!" });
      onAction();
    } catch (err: any) {
      toast({ title: "Error", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    }
  };

  const handleBan = async () => {
    if (!confirm(`Ban ${player.name || player.email}?`)) return;
    try {
      await ban({ id: player.id });
      toast({ title: "Player banned" });
      onAction();
    } catch (err: any) {
      toast({ title: "Error", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    }
  };

  const handleAddBalance = async () => {
    try {
      await addBalance({ id: player.id, data: { amount: parseFloat(amount) } });
      toast({ title: `${amount} Store Tokens added to ${player.name || player.email}` });
      setBalanceOpen(false);
      setAmount("");
      onAction();
    } catch (err: any) {
      toast({ title: "Error", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    }
  };

  const handleSetBalance = async () => {
    try {
      await customFetch(`/api/admin/players/${player.id}/set-balance`, {
        method: "POST",
        body: JSON.stringify({ amount: parseFloat(amount) }),
      });
      toast({ title: `Balance set to ${amount} Store Tokens for ${player.name || player.email}` });
      setBalanceOpen(false);
      setAmount("");
      onAction();
    } catch (err: any) {
      toast({ title: "Error", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    }
  };

  const handleDelete = async () => {
    setIsDeleting(true);
    try {
      await deletePlayer({ id: player.id });
      toast({ title: "Player deleted", description: `${player.name || player.email} has been permanently deleted.` });
      setDeleteOpen(false);
      onAction();
    } catch (err: any) {
      toast({ title: "Error", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    } finally {
      setIsDeleting(false);
    }
  };

  const handleToggleEarlyBird = async () => {
    setEbLoading(true);
    try {
      if (player.earlyBird) {
        await customFetch(`/api/admin/players/${player.id}/early-bird`, { method: "DELETE" });
        toast({ title: "Early Bird badge removed" });
      } else {
        await customFetch(`/api/admin/players/${player.id}/early-bird`, { method: "POST" });
        toast({ title: "🐣 Early Bird badge granted!", description: "Player now has lifetime free store access." });
      }
      onAction();
    } catch (err: any) {
      toast({ title: "Error", description: err?.data?.error || "Something went wrong", variant: "destructive" });
    } finally {
      setEbLoading(false);
    }
  };

  const statusColor = {
    pending: "bg-yellow-500/20 text-yellow-400 border-yellow-500/30",
    active: "bg-green-500/20 text-green-400 border-green-500/30",
    banned: "bg-destructive/20 text-destructive border-destructive/30",
  }[player.status] ?? "bg-secondary text-muted-foreground border-border";

  const canGrantEB = !player.earlyBird && earlyBirdCount >= earlyBirdLimit;

  return (
    <div className="bg-card border border-card-border rounded-xl p-4">
      <div className="flex items-start justify-between gap-2 mb-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="font-semibold text-sm truncate">{player.name || "—"}</span>
            {player.earlyBird && (
              <span className="inline-flex items-center gap-0.5 text-[10px] font-bold bg-amber-500/20 text-amber-400 border border-amber-500/40 rounded-full px-1.5 py-0.5">
                🐣 Early Bird
              </span>
            )}
          </div>
          <div className="text-xs text-muted-foreground">{player.email}</div>
          {player.handle && <div className="text-xs text-accent">@{player.handle}</div>}
        </div>
        <span className={cn("text-xs px-2 py-0.5 rounded-full border capitalize shrink-0", statusColor)}>
          {player.status}
        </span>
      </div>

      <div className="flex items-center justify-between text-xs text-muted-foreground mb-3">
        <span>Balance: <span className="text-foreground font-medium"><GoldCoin amount={player.balance.toFixed(0)} /></span></span>
        <span>Matches: <span className="text-foreground font-medium">{player.matchesPlayed}</span></span>
        {player.uid && <span>UID: <span className="font-mono text-foreground">{player.uid}</span></span>}
      </div>

      <div className="flex gap-2 flex-wrap">
        {player.status === "pending" && (
          <Button size="sm" className="h-7 text-xs flex-1" onClick={handleVerify}>Verify</Button>
        )}
        {player.status !== "banned" && (
          <Button variant="destructive" size="sm" className="h-7 text-xs flex-1" onClick={handleBan}>Ban</Button>
        )}
        <Dialog open={balanceOpen} onOpenChange={(o) => { setBalanceOpen(o); if (!o) { setAmount(""); setBalanceMode("add"); } }}>
          <DialogTrigger asChild>
            <Button variant="outline" size="sm" className="h-7 text-xs flex-1">Balance</Button>
          </DialogTrigger>
          <DialogContent className="max-w-sm">
            <DialogHeader><DialogTitle>Manage Balance</DialogTitle></DialogHeader>
            <div className="space-y-3">
              <p className="text-sm text-muted-foreground">Player: <strong>{player.name || player.email}</strong></p>
              <p className="text-xs text-muted-foreground">Current balance: <GoldCoin amount={player.balance.toFixed(0)} /></p>
              <div className="flex rounded-lg bg-secondary p-1 gap-1">
                <button
                  onClick={() => setBalanceMode("add")}
                  className={`flex-1 text-xs py-1.5 rounded-md font-medium transition-all ${balanceMode === "add" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"}`}
                >
                  + Add Balance
                </button>
                <button
                  onClick={() => setBalanceMode("set")}
                  className={`flex-1 text-xs py-1.5 rounded-md font-medium transition-all ${balanceMode === "set" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"}`}
                >
                  Set Balance
                </button>
              </div>
              <div className="space-y-1.5">
                <Label>{balanceMode === "add" ? "Amount to Add" : "New Balance"} (Store Tokens)</Label>
                <Input type="number" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="Enter amount" min="0" />
              </div>
              {balanceMode === "set" && amount && (
                <p className="text-xs text-yellow-400 bg-yellow-500/10 border border-yellow-500/20 rounded-lg px-3 py-2">
                  Balance will be set to exactly <strong>{amount}</strong> coins (replaces current balance)
                </p>
              )}
              <Button
                className="w-full"
                onClick={balanceMode === "add" ? handleAddBalance : handleSetBalance}
                disabled={!amount}
              >
                {balanceMode === "add" ? "Add Balance" : "Set Balance"}
              </Button>
            </div>
          </DialogContent>
        </Dialog>

        <button
          onClick={handleToggleEarlyBird}
          disabled={ebLoading || canGrantEB}
          title={canGrantEB ? "Early Bird limit of 100 reached" : player.earlyBird ? "Revoke Early Bird badge" : "Grant Early Bird badge"}
          className={cn(
            "h-7 px-2.5 rounded-lg text-xs font-semibold border transition-colors flex items-center gap-1 shrink-0",
            player.earlyBird
              ? "bg-amber-500/20 text-amber-400 border-amber-500/40 hover:bg-amber-500/30"
              : canGrantEB
              ? "bg-secondary text-muted-foreground border-border opacity-50 cursor-not-allowed"
              : "bg-secondary text-muted-foreground border-border hover:bg-amber-500/15 hover:text-amber-400 hover:border-amber-500/30"
          )}
        >
          <Bird className="w-3 h-3" />
          {ebLoading ? "..." : player.earlyBird ? "EB ✓" : "EB"}
        </button>

        <Dialog open={deleteOpen} onOpenChange={setDeleteOpen}>
          <DialogTrigger asChild>
            <Button variant="outline" size="sm" className="h-7 w-7 p-0 shrink-0 text-destructive border-destructive/40 hover:bg-destructive/10">
              <Trash2 className="w-3.5 h-3.5" />
            </Button>
          </DialogTrigger>
          <DialogContent className="max-w-sm">
            <DialogHeader>
              <DialogTitle>Delete Player</DialogTitle>
              <DialogDescription>
                This will permanently delete <strong>{player.name || player.email}</strong>'s account. This action cannot be undone.
              </DialogDescription>
            </DialogHeader>
            <DialogFooter className="gap-2">
              <Button variant="outline" onClick={() => setDeleteOpen(false)} disabled={isDeleting}>Cancel</Button>
              <Button variant="destructive" onClick={handleDelete} disabled={isDeleting}>
                {isDeleting ? "Deleting…" : "Delete Permanently"}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </div>
  );
}

export default function AdminPlayersPage() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<typeof STATUS_FILTERS[number]>("all");
  const { data, isLoading, refetch } = useAdminListPlayers({ search: search || undefined, status });
  const [ebCount, setEbCount] = useState<{ count: number; limit: number; remaining: number } | null>(null);

  const fetchEBCount = async () => {
    try {
      const res = await customFetch<{ count: number; limit: number; remaining: number }>("/api/admin/early-bird/count");
      setEbCount(res);
    } catch {}
  };

  useEffect(() => { fetchEBCount(); }, []);

  const handleAction = () => { refetch(); fetchEBCount(); };

  return (
    <AppLayout title="Players">
      <div className="space-y-4 pb-4">

        {ebCount !== null && (
          <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl px-4 py-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="text-lg">🐣</span>
              <div>
                <p className="text-xs font-bold text-amber-400">Early Bird Badges</p>
                <p className="text-[11px] text-muted-foreground">Lifetime free store access · max {ebCount.limit}</p>
              </div>
            </div>
            <div className="text-right">
              <p className="text-lg font-black text-amber-400">{ebCount.count}<span className="text-xs font-medium text-muted-foreground">/{ebCount.limit}</span></p>
              <p className="text-[10px] text-muted-foreground">{ebCount.remaining} remaining</p>
            </div>
          </div>
        )}

        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
            <Input
              type="search"
              placeholder="Search players..."
              className="pl-9"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>

        <div className="flex gap-2 overflow-x-auto pb-1">
          {STATUS_FILTERS.map((f) => (
            <button
              key={f}
              onClick={() => setStatus(f)}
              className={cn(
                "px-3 py-1.5 rounded-full text-xs font-medium shrink-0 border transition-all capitalize",
                status === f ? "bg-primary text-primary-foreground border-primary" : "bg-secondary text-muted-foreground border-border hover:text-foreground"
              )}
            >
              {f}
            </button>
          ))}
        </div>

        {isLoading ? (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => <Skeleton key={i} className="h-28 rounded-xl" />)}
          </div>
        ) : data?.length ? (
          <div className="space-y-3">
            {data.map((p) => (
              <PlayerRow
                key={p.id}
                player={p}
                earlyBirdCount={ebCount?.count ?? 0}
                earlyBirdLimit={ebCount?.limit ?? 100}
                onAction={handleAction}
              />
            ))}
          </div>
        ) : (
          <div className="text-center py-16 text-muted-foreground">No players found</div>
        )}
      </div>
    </AppLayout>
  );
}
