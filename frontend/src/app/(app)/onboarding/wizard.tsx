"use client";

import { useSignedIn } from "@/components/auth/auth-provider";

import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  ErrorState,
  LoadingRows,
  PageHeader,
  PreviewNotice,
  SaveStatus,
} from "@/components/common/states";
import { PreferencesForm } from "@/components/profile/preferences-form";
import { ProfileForm } from "@/components/profile/profile-form";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import {
  EMPTY_BUNDLE,
  toProfileInput,
  useCompleteOnboarding,
  useProfile,
  useSavePreferences,
  useSaveProfile,
  type Preferences,
  type ProfileBundle,
  type ProfileInput,
} from "@/lib/api/profile";

const STEPS = ["About you", "Skills", "Preferences", "Resume"] as const;

export function OnboardingWizard() {
  const signedIn = useSignedIn();
  const query = useProfile();
  if (signedIn && query.isPending) return <LoadingRows rows={4} />;
  if (query.isError) return <ErrorState error={query.error} />;
  return <Steps data={query.data ?? EMPTY_BUNDLE} />;
}

function Steps({ data }: { data: ProfileBundle }) {
  const signedIn = useSignedIn();
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [profile, setProfile] = useState<ProfileInput>(toProfileInput(data.profile));
  const [prefs, setPrefs] = useState<Preferences>(data.preferences);
  const saveProfile = useSaveProfile();
  const savePrefs = useSavePreferences();
  const complete = useCompleteOnboarding();
  const busy = saveProfile.isPending || savePrefs.isPending || complete.isPending;
  const error = saveProfile.error ?? savePrefs.error ?? complete.error;

  async function next() {
    if (!signedIn) {
      setStep((s) => Math.min(s + 1, STEPS.length - 1));
      return;
    }
    if (step <= 1) await saveProfile.mutateAsync(profile);
    if (step === 2) await savePrefs.mutateAsync(prefs);
    if (step === STEPS.length - 1) {
      await complete.mutateAsync(undefined);
      router.push("/dashboard");
      return;
    }
    setStep((s) => s + 1);
  }

  return (
    <div className="mx-auto grid max-w-3xl gap-6">
      <PageHeader
        title="Let's set you up"
        description="A few minutes now makes every recommendation and draft better. You can change all of it later."
      />
      <PreviewNotice />
      <div className="grid gap-2">
        <div className="flex justify-between text-sm text-muted-foreground">
          <span>
            Step {step + 1} of {STEPS.length}: {STEPS[step]}
          </span>
        </div>
        <Progress value={((step + 1) / STEPS.length) * 100} aria-label="Setup progress" />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{STEPS[step]}</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-6">
          {step === 0 ? (
            <ProfileForm value={profile} onChange={setProfile} section="about" />
          ) : null}
          {step === 1 ? (
            <ProfileForm value={profile} onChange={setProfile} section="skills" />
          ) : null}
          {step === 2 ? <PreferencesForm value={prefs} onChange={setPrefs} /> : null}
          {step === 3 ? (
            <p className="text-sm text-muted-foreground">
              Next, upload your resume on the Resumes page. CareerPilot reads it, suggests skills
              and facts for you to confirm, and uses it to rank opportunities. You can finish setup
              now and upload it right after.
            </p>
          ) : null}
          <div className="flex flex-wrap items-center gap-3">
            <Button
              variant="outline"
              disabled={step === 0 || busy}
              onClick={() => setStep((s) => s - 1)}
            >
              Back
            </Button>
            <Button disabled={busy} onClick={() => void next().catch(() => undefined)}>
              {step === STEPS.length - 1 ? "Finish setup" : "Save and continue"}
            </Button>
            <SaveStatus pending={busy} error={error} saved={false} />
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
