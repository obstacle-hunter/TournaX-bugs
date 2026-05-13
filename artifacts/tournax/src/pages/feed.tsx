import { useState, useEffect, useRef, useCallback } from "react";
import { Link } from "wouter";
import {
  Camera, Clapperboard, Radio, Heart, MessageCircle, Send, X, ImageIcon,
  Play, ExternalLink, Search, Flame, TrendingUp, Users, Zap
} from "lucide-react";
import { customFetch, useFollowUser, useUnfollowUser } from "@workspace/api-client-react";
import type { UserProfile } from "@workspace/api-client-react";
import { useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, Star, UserPlus, UserCheck } from "lucide-react";
import { AppLayout } from "@/components/layout/AppLayout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { useToast } from "@/hooks/use-toast";
import { useAuth } from "@/contexts/useAuth";
import { SharePostDialog, PostCard } from "@/components/posts/PostsFeed";
import type { Post } from "@/components/posts/PostsFeed";

type FeedTab = "foryou" | "clips" | "live";

interface StreamPost extends Post {
  streamUrl?: string;
  streamPlatform?: "youtube" | "discord" | "twitch" | "other";
  isLive?: boolean;
}

function getPlatform(url: string): "youtube" | "discord" | "twitch" | "other" {
  if (!url) return "other";
  if (url.includes("youtube.com") || url.includes("youtu.be")) return "youtube";
  if (url.includes("discord.gg") || url.includes("discord.com")) return "discord";
  if (url.includes("twitch.tv")) return "twitch";
  return "other";
}

function getPlatformIcon(platform: string) {
  if (platform === "youtube") return (
    <svg viewBox="0 0 24 24" className="w-4 h-4" fill="currentColor">
      <path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/>
    </svg>
  );
  if (platform === "discord") return (
    <svg viewBox="0 0 24 24" className="w-4 h-4" fill="currentColor">
      <path d="M20.317 4.37a19.791 19.791 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.864-.608 1.25a18.27 18.27 0 0 0-5.487 0 12.64 12.64 0 0 0-.617-1.25.077.077 0 0 0-.079-.037A19.736 19.736 0 0 0 3.677 4.37a.07.07 0 0 0-.032.027C.533 9.046-.32 13.58.099 18.057.1 18.079.11 18.1.128 18.114a19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028 14.09 14.09 0 0 0 1.226-1.994.076.076 0 0 0-.041-.106 13.107 13.107 0 0 1-1.872-.892.077.077 0 0 1-.008-.128 10.2 10.2 0 0 0 .372-.292.074.074 0 0 1 .077-.01c3.928 1.793 8.18 1.793 12.062 0a.074.074 0 0 1 .078.01c.12.098.246.198.373.292a.077.077 0 0 1-.006.127 12.299 12.299 0 0 1-1.873.892.077.077 0 0 0-.041.107c.36.698.772 1.362 1.225 1.993a.076.076 0 0 0 .084.028 19.839 19.839 0 0 0 6.002-3.03.077.077 0 0 0 .032-.054c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 0 0-.031-.03z"/>
    </svg>
  );
  if (platform === "twitch") return (
    <svg viewBox="0 0 24 24" className="w-4 h-4" fill="currentColor">
      <path d="M11.571 4.714h1.715v5.143H11.57zm4.715 0H18v5.143h-1.714zM6 0L1.714 4.286v15.428h5.143V24l4.286-4.286h3.428L22.286 12V0zm14.571 11.143l-3.428 3.428h-3.429l-3 3v-3H6.857V1.714h13.714z"/>
    </svg>
  );
  return <Radio className="w-4 h-4" />;
}

function getPlatformColor(platform: string) {
  if (platform === "youtube") return "text-red-400 bg-red-500/10 border-red-500/20";
  if (platform === "discord") return "text-indigo-400 bg-indigo-500/10 border-indigo-500/20";
  if (platform === "twitch") return "text-purple-400 bg-purple-500/10 border-purple-500/20";
  return "text-primary bg-primary/10 border-primary/20";
}

function StreamCard({ post }: { post: StreamPost }) {
  const [liked, setLiked] = useState(post.isLiked);
  const [likeCount, setLikeCount] = useState(post.likesCount);
  const platform = getPlatform(post.imageUrl || "");

  function avatarSrc(avatar: string | null) {
    if (!avatar) return null;
    if (avatar.startsWith("/objects/")) return `/api/storage${avatar}`;
    return avatar;
  }

  const src = avatarSrc(post.userAvatar);
  const isImg = src && (src.startsWith("/") || src.startsWith("http"));

  const toggleLike = async () => {
    const prev = liked;
    setLiked(!prev);
    setLikeCount((c) => (prev ? c - 1 : c + 1));
    try {
      await customFetch(`/api/posts/${post.id}/like`, { method: "POST" });
    } catch {
      setLiked(prev);
      setLikeCount((c) => (prev ? c + 1 : c - 1));
    }
  };

  function formatRelative(iso: string) {
    const diff = Date.now() - new Date(iso).getTime();
    const mins = Math.floor(diff / 60000);
    if (mins < 1) return "just now";
    if (mins < 60) return `${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs}h ago`;
    return `${Math.floor(hrs / 24)}d ago`;
  }

  return (
    <div className="bg-card border border-card-border rounded-2xl overflow-hidden">
      <div className="flex items-center gap-2.5 px-4 py-3">
        <div className="w-8 h-8 rounded-xl overflow-hidden shrink-0">
          {isImg ? (
            <img src={src} alt="avatar" className="w-full h-full object-cover" />
          ) : (
            <div className="w-full h-full bg-primary/20 flex items-center justify-center text-sm">{post.userAvatar || "🎮"}</div>
          )}
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm font-semibold truncate">{post.userName || `@${post.userHandle}`}</p>
          <p className="text-[10px] text-muted-foreground">@{post.userHandle} · {formatRelative(post.createdAt)}</p>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="flex items-center gap-1 text-xs font-bold text-red-400 bg-red-500/10 border border-red-500/20 rounded-full px-2 py-0.5">
            <span className="w-1.5 h-1.5 rounded-full bg-red-400 animate-pulse" />
            LIVE
          </span>
        </div>
      </div>

      <a href={post.imageUrl} target="_blank" rel="noopener noreferrer" className="block mx-4 mb-3">
        <div className={cn("flex items-center gap-3 border rounded-2xl px-4 py-4 hover:opacity-80 transition-opacity group", getPlatformColor(platform))}>
          <div className={cn("w-10 h-10 rounded-xl flex items-center justify-center shrink-0 border", getPlatformColor(platform))}>
            {getPlatformIcon(platform)}
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-bold capitalize">{platform === "other" ? "Live Stream" : platform} Stream</p>
            <p className="text-xs opacity-70 truncate">{post.imageUrl}</p>
          </div>
          <ExternalLink className="w-4 h-4 opacity-60 group-hover:opacity-100 transition-opacity shrink-0" />
        </div>
      </a>

      {post.caption && (
        <div className="px-4 pb-2">
          <p className="text-sm text-foreground">{post.caption}</p>
        </div>
      )}

      <div className="flex items-center gap-4 px-4 py-2.5 border-t border-border/50">
        <button onClick={toggleLike} className="flex items-center gap-1.5 group">
          <Heart className={cn("w-5 h-5 transition-all", liked ? "fill-red-500 text-red-500 scale-110" : "text-muted-foreground group-hover:text-red-400")} />
          <span className={cn("text-sm tabular-nums", liked ? "text-red-500" : "text-muted-foreground")}>{likeCount}</span>
        </button>
        <Link href={`/profile/${post.userHandle}`}>
          <span className="text-xs text-muted-foreground hover:text-primary transition-colors">View Profile</span>
        </Link>
      </div>
    </div>
  );
}

function ShareStreamDialog({ onSuccess }: { onSuccess: () => void }) {
  const { toast } = useToast();
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [streamUrl, setStreamUrl] = useState("");
  const [caption, setCaption] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const reset = () => { setStreamUrl(""); setCaption(""); };

  const platform = getPlatform(streamUrl);

  const handleSubmit = async () => {
    if (!streamUrl.trim()) {
      toast({ title: "Enter a stream URL", variant: "destructive" });
      return;
    }
    setIsSubmitting(true);
    try {
      await customFetch("/api/posts", {
        method: "POST",
        body: JSON.stringify({ imageUrl: streamUrl.trim(), mediaType: "stream", caption: caption.trim() || null }),
      });
      toast({ title: "Stream shared! 🔴", description: "Your live stream is now in the feed." });
      reset();
      setOpen(false);
      onSuccess();
    } catch (err: any) {
      toast({ title: "Error", description: err?.message || err?.data?.error || "Failed to share", variant: "destructive" });
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!user) return null;

  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (!v) reset(); }}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline" className="gap-1.5 border-red-500/30 text-red-400 hover:bg-red-500/10">
          <Radio className="w-3.5 h-3.5" /> Go Live
        </Button>
      </DialogTrigger>
      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Radio className="w-4 h-4 text-red-400" />
            Share Live Stream
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-1.5">
            <Label>Stream Link</Label>
            <Input
              placeholder="YouTube, Twitch, Discord link..."
              value={streamUrl}
              onChange={(e) => setStreamUrl(e.target.value)}
            />
            {streamUrl && (
              <div className={cn("flex items-center gap-2 text-xs px-3 py-1.5 rounded-lg border", getPlatformColor(platform))}>
                {getPlatformIcon(platform)}
                <span className="capitalize font-medium">{platform === "other" ? "Custom stream" : platform} detected</span>
              </div>
            )}
          </div>
          <div className="space-y-1.5">
            <Label>Caption <span className="text-muted-foreground font-normal">(optional)</span></Label>
            <Textarea
              placeholder="Tell viewers what you're playing..."
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
              rows={2}
              className="resize-none"
            />
          </div>
          <Button className="w-full bg-red-500 hover:bg-red-600" onClick={handleSubmit} disabled={isSubmitting || !streamUrl.trim()}>
            {isSubmitting ? "Sharing..." : "Share Stream"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function ClipsFeed({ refreshSignal }: { refreshSignal: number }) {
  const [clips, setClips] = useState<Post[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    customFetch<Post[]>("/api/posts?mediaType=clip&limit=20")
      .then(setClips).catch(() => setClips([])).finally(() => setLoading(false));
  }, [refreshSignal]);

  if (loading) return (
    <div className="space-y-3">
      {[1, 2, 3].map(i => <Skeleton key={i} className="h-72 rounded-2xl" />)}
    </div>
  );

  if (!clips.length) return (
    <div className="text-center py-16">
      <Clapperboard className="w-12 h-12 mx-auto mb-3 text-muted-foreground/30" />
      <h3 className="font-semibold text-base mb-1">No clips yet</h3>
      <p className="text-muted-foreground text-sm">Share your best Free Fire & BGMI moments!</p>
    </div>
  );

  return (
    <div className="space-y-3">
      {clips.map(clip => <PostCard key={clip.id} post={clip} />)}
    </div>
  );
}

function LiveFeed({ refreshSignal }: { refreshSignal: number }) {
  const [streams, setStreams] = useState<StreamPost[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    customFetch<StreamPost[]>("/api/posts?mediaType=stream&limit=20")
      .then(setStreams).catch(() => setStreams([])).finally(() => setLoading(false));
  }, [refreshSignal]);

  if (loading) return (
    <div className="space-y-3">
      {[1, 2].map(i => <Skeleton key={i} className="h-40 rounded-2xl" />)}
    </div>
  );

  if (!streams.length) return (
    <div className="text-center py-16">
      <div className="relative inline-block mb-3">
        <Radio className="w-12 h-12 text-muted-foreground/30" />
        <span className="absolute -top-1 -right-1 w-3 h-3 rounded-full bg-red-400/30" />
      </div>
      <h3 className="font-semibold text-base mb-1">No live streams right now</h3>
      <p className="text-muted-foreground text-sm">Share your YouTube, Twitch, or Discord stream!</p>
    </div>
  );

  return (
    <div className="space-y-3">
      {streams.map(stream => <StreamCard key={stream.id} post={stream} />)}
    </div>
  );
}

function MainFeed({ refreshSignal }: { refreshSignal: number }) {
  const [posts, setPosts] = useState<Post[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    customFetch<Post[]>("/api/posts?limit=30")
      .then(setPosts).catch(() => setPosts([])).finally(() => setLoading(false));
  }, [refreshSignal]);

  if (loading) return (
    <div className="space-y-3">
      {[1, 2, 3].map(i => <Skeleton key={i} className="h-72 rounded-2xl" />)}
    </div>
  );

  if (!posts.length) return (
    <div className="text-center py-16">
      <div className="text-5xl mb-3">📸</div>
      <h3 className="font-semibold text-base mb-1">Feed empty hai</h3>
      <p className="text-muted-foreground text-sm">Pehli post share kar aur community start kar!</p>
    </div>
  );

  return (
    <div className="space-y-3">
      {posts.map(post =>
        post.mediaType === "stream"
          ? <StreamCard key={post.id} post={post as StreamPost} />
          : <PostCard key={post.id} post={post} />
      )}
    </div>
  );
}

function PlayerCard({ profile }: { profile: UserProfile }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [following, setFollowing] = useState(profile.isFollowing ?? false);
  const { mutateAsync: follow, isPending: isFollowing } = useFollowUser();
  const { mutateAsync: unfollow, isPending: isUnfollowing } = useUnfollowUser();
  const isSelf = user?.id === profile.id;

  const handleFollowToggle = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    const wasFollowing = following;
    setFollowing(!wasFollowing);
    try {
      if (wasFollowing) {
        await unfollow({ handle: profile.handle! });
      } else {
        await follow({ handle: profile.handle! });
      }
      queryClient.invalidateQueries({ queryKey: ["exploreUsers"] });
    } catch {
      setFollowing(wasFollowing);
      toast({ title: "Action failed", description: "Could not update follow status.", variant: "destructive" });
    }
  };

  const card = (
    <div className="flex items-center gap-3 bg-card border border-primary/20 rounded-2xl px-4 py-3 hover:border-primary/40 transition-all cursor-pointer">
      {(profile.avatar?.startsWith("/") || profile.avatar?.startsWith("http")) ? (
        <img src={profile.avatar.startsWith("/objects/") ? `/api/storage${profile.avatar}` : profile.avatar} alt="avatar" className="w-12 h-12 rounded-2xl object-cover bg-secondary shrink-0" />
      ) : (
        <div className="w-12 h-12 rounded-2xl bg-primary/20 flex items-center justify-center text-2xl shrink-0">
          {profile.avatar || "🎮"}
        </div>
      )}
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-1.5 mb-0.5">
          <span className="font-bold text-sm truncate">{profile.name || `@${profile.handle}`}</span>
          {(profile.role === "host" || profile.role === "admin") && (
            <ShieldCheck className={`w-3.5 h-3.5 shrink-0 ${profile.role === "admin" ? "text-primary" : "text-orange-400"}`} />
          )}
        </div>
        <div className="text-xs text-muted-foreground">@{profile.handle || "no handle"}</div>
        <div className="flex items-center gap-2 mt-1 text-xs text-muted-foreground">
          <span>{profile.followersCount} followers</span>
          {profile.matchesCount ? <span>· {profile.matchesCount} matches</span> : null}
          {profile.rating && <span className="flex items-center gap-0.5 text-yellow-400"><Star className="w-3 h-3 fill-yellow-400" />{profile.rating.toFixed(1)}</span>}
        </div>
      </div>
      {user && !isSelf && profile.handle && (
        <Button
          size="sm"
          variant={following ? "secondary" : "default"}
          className="h-7 px-2.5 text-xs gap-1 shrink-0"
          onClick={handleFollowToggle}
          disabled={isFollowing || isUnfollowing}
        >
          {following
            ? <><UserCheck className="w-3 h-3" /> Following</>
            : <><UserPlus className="w-3 h-3" /> Follow</>
          }
        </Button>
      )}
    </div>
  );

  if (!profile.handle) return card;
  return <Link href={`/profile/${profile.handle}`}>{card}</Link>;
}

const GAMES = ["BGMI", "Free Fire", "COD Mobile", "Valorant", "PUBG PC", "Clash Royale", "Mobile Legends"];

function PlayersFeed({ search, game }: { search: string; game: string }) {
  const [data, setData] = useState<{ recommendedHosts: any[]; mostActivePlayers: any[] } | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    setIsLoading(true);
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (game) params.set("game", game);
    customFetch<{ recommendedHosts: any[]; mostActivePlayers: any[] }>(
      `/api/users/explore${params.toString() ? `?${params}` : ""}`
    )
      .then(setData)
      .catch(() => setData(null))
      .finally(() => setIsLoading(false));
  }, [search, game]);

  const allUsers = [
    ...(data?.recommendedHosts ?? []),
    ...(data?.mostActivePlayers ?? []),
  ];

  return (
    <div className="space-y-2">
      {isLoading ? (
        <div className="space-y-2">
          {[1, 2, 3, 4].map(i => <Skeleton key={i} className="h-16 rounded-2xl" />)}
        </div>
      ) : allUsers.length > 0 ? (
        <div className="flex flex-col gap-2">
          {allUsers.map(p => <PlayerCard key={p.id} profile={p} />)}
        </div>
      ) : (
        <div className="text-center py-16">
          <Users className="w-12 h-12 mx-auto mb-3 text-muted-foreground/30" />
          <h3 className="font-semibold text-base mb-1">No players found</h3>
          <p className="text-muted-foreground text-sm">
            {game ? `No ${game} players match your search` : "Try a different name or game"}
          </p>
        </div>
      )}
    </div>
  );
}

const TABS: { id: FeedTab; label: string; icon: React.ReactNode }[] = [
  { id: "foryou", label: "For You", icon: <Flame className="w-3.5 h-3.5" /> },
  { id: "clips", label: "Clips", icon: <Clapperboard className="w-3.5 h-3.5" /> },
  { id: "live", label: "Live", icon: <Radio className="w-3.5 h-3.5" /> },
];

export default function FeedPage() {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState<FeedTab>("foryou");
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [search, setSearch] = useState("");
  const [selectedGame, setSelectedGame] = useState("");

  const refresh = useCallback(() => setRefreshSignal(s => s + 1), []);

  return (
    <AppLayout title="Social Feed">
      <div className="flex flex-col min-h-full">
        <div className="sticky top-0 z-20 bg-background/95 backdrop-blur-sm border-b border-border pb-0">
          <div className="flex items-center justify-between px-4 pt-3 pb-2">
            <div>
              <h1 className="text-lg font-black tracking-tight">Community Feed</h1>
              <p className="text-xs text-muted-foreground">Gaming moments, clips & live streams</p>
            </div>
            <div className="flex items-center gap-2">
              {user?.role !== "admin" && (
                <>
                  <ShareStreamDialog onSuccess={refresh} />
                  <SharePostDialog onSuccess={refresh} />
                </>
              )}
            </div>
          </div>

          <div className="px-4 pb-2 space-y-2">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
              <Input
                type="search"
                placeholder="Search players, hosts..."
                className="pl-9 h-9 text-sm"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            {search && (
              <div className="flex gap-1.5 overflow-x-auto pb-0.5 no-scrollbar">
                <button
                  onClick={() => setSelectedGame("")}
                  className={cn(
                    "shrink-0 text-xs px-2.5 py-1 rounded-full border font-medium transition-all",
                    !selectedGame
                      ? "bg-primary text-primary-foreground border-primary"
                      : "border-border text-muted-foreground hover:border-primary/40"
                  )}
                >
                  All
                </button>
                {GAMES.map(g => (
                  <button
                    key={g}
                    onClick={() => setSelectedGame(selectedGame === g ? "" : g)}
                    className={cn(
                      "shrink-0 text-xs px-2.5 py-1 rounded-full border font-medium transition-all",
                      selectedGame === g
                        ? "bg-primary text-primary-foreground border-primary"
                        : "border-border text-muted-foreground hover:border-primary/40"
                    )}
                  >
                    {g}
                  </button>
                ))}
              </div>
            )}
          </div>

          {!search && (
            <div className="flex gap-0.5 px-4 pb-0">
              {TABS.map(tab => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={cn(
                    "flex-1 flex items-center justify-center gap-1.5 py-2.5 text-xs font-semibold transition-all border-b-2",
                    activeTab === tab.id
                      ? "text-primary border-primary"
                      : "text-muted-foreground border-transparent hover:text-foreground"
                  )}
                >
                  {tab.id === "live" ? (
                    <span className="relative flex items-center gap-1">
                      {tab.icon}
                      {tab.label}
                      <span className="absolute -top-0.5 -right-2 w-1.5 h-1.5 rounded-full bg-red-400 animate-pulse" />
                    </span>
                  ) : (
                    <span className="flex items-center gap-1">{tab.icon}{tab.label}</span>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="flex-1 px-4 py-4">
          {search ? (
            <PlayersFeed search={search} game={selectedGame} />
          ) : (
            <>
              {activeTab === "foryou" && <MainFeed refreshSignal={refreshSignal} />}
              {activeTab === "clips" && <ClipsFeed refreshSignal={refreshSignal} />}
              {activeTab === "live" && <LiveFeed refreshSignal={refreshSignal} />}
            </>
          )}
        </div>
      </div>
    </AppLayout>
  );
}
