"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { useState } from "react";

import {
  ErrorState,
  LoadingRows,
  PageHeader,
  PreviewNotice,
  SaveStatus,
} from "@/components/common/states";
import { FactsPanel } from "@/components/profile/facts-panel";
import { PreferencesForm } from "@/components/profile/preferences-form";
import { ProfileForm } from "@/components/profile/profile-form";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  EMPTY_BUNDLE,
  toProfileInput,
  useProfile,
  useSavePreferences,
  useSaveProfile,
  type Preferences,
  type ProfileBundle,
  type ProfileInput,
} from "@/lib/api/profile";

export function ProfileView() {
  const signedIn = useSignedIn();
  const query = useProfile();
  if (signedIn && query.isPending) return <LoadingRows rows={4} />;
  if (query.isError) return <ErrorState error={query.error} />;
  // Keyed so the editors start from fresh server data after each load.
  const data = query.data ?? EMPTY_BUNDLE;
  return <Editors key={data.profile.onboarding_completed_at ?? "new"} data={data} />;
}

function Editors({ data }: { data: ProfileBundle }) {
  const signedIn = useSignedIn();
  const [profile, setProfile] = useState<ProfileInput>(toProfileInput(data.profile));
  const [prefs, setPrefs] = useState<Preferences>(data.preferences);
  const saveProfile = useSaveProfile();
  const savePrefs = useSavePreferences();

  return (
    <div className="grid gap-6">
      <PageHeader
        title="Career profile"
        description="Used to rank opportunities for you and to ground every AI draft in facts you confirmed."
      />
      <PreviewNotice />
      {data.missing.length > 0 && signedIn ? (
        <p className="text-sm text-muted-foreground">
          Still worth filling in: {data.missing.map((m) => m.replaceAll("_", " ")).join(", ")}.
        </p>
      ) : null}
      <Tabs defaultValue="profile">
        <TabsList>
          <TabsTrigger value="profile">Profile and skills</TabsTrigger>
          <TabsTrigger value="preferences">Preferences</TabsTrigger>
          <TabsTrigger value="facts">Facts</TabsTrigger>
        </TabsList>
        <TabsContent value="profile">
          <Card>
            <CardContent className="grid gap-6 pt-6">
              <ProfileForm value={profile} onChange={setProfile} />
              <div className="flex items-center gap-3">
                <Button
                  disabled={!signedIn || saveProfile.isPending}
                  onClick={() => saveProfile.mutate(profile)}
                >
                  Save profile
                </Button>
                <SaveStatus
                  pending={saveProfile.isPending}
                  error={saveProfile.error}
                  saved={saveProfile.isSuccess}
                />
              </div>
            </CardContent>
          </Card>
        </TabsContent>
        <TabsContent value="preferences">
          <Card>
            <CardContent className="grid gap-6 pt-6">
              <PreferencesForm value={prefs} onChange={setPrefs} />
              <div className="flex items-center gap-3">
                <Button
                  disabled={!signedIn || savePrefs.isPending}
                  onClick={() => savePrefs.mutate(prefs)}
                >
                  Save preferences
                </Button>
                <SaveStatus
                  pending={savePrefs.isPending}
                  error={savePrefs.error}
                  saved={savePrefs.isSuccess}
                />
              </div>
            </CardContent>
          </Card>
        </TabsContent>
        <TabsContent value="facts">
          <Card>
            <CardContent className="pt-6">
              <FactsPanel />
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
