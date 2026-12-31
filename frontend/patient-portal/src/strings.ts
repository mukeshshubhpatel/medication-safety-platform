// Every word the patient sees lives here, so another language can be added later
// by adding a second dictionary with the same keys. English only for now.
// Write for a 5th-grade reading level: short words, short sentences.

export const en = {
  appName: "My Medicine Check",
  readAloud: "Read to me",
  stopReading: "Stop",
  back: "Back",
  next: "Next",
  done: "Done",
  cancel: "Cancel",
  save: "Save",
  yes: "Yes",
  no: "No",
  notSure: "Not sure",
  loading: "One moment…",
  somethingWrong: "Something went wrong. Please try again.",
  offline: "We could not reach the server. Check your internet and try again.",

  // sign in
  signInTitle: "Sign in",
  signInIntro: "Use your phone number and your PIN.",
  phone: "Phone number",
  pin: "PIN (4 to 6 numbers)",
  pinAgain: "Type your PIN again",
  signIn: "Sign in",
  newHere: "New here? Make an account",
  startNow: "Start without signing in",
  startNowNote:
    "What you send goes to your care team. This app does not give medical advice. " +
    "In an emergency, call 911. Your answers stay on this page until you close it.",
  orSignIn: "Or sign in",
  staffLink: "Pharmacists and doctors: open the clinical portal",
  haveAccount: "I already have an account",

  // register
  registerTitle: "Make an account",
  yourName: "Your name",
  birthDate: "Date of birth (you can skip this)",
  helperName: "Is someone helping you? Their name (you can skip this)",
  pinTips: "Pick numbers that are easy for you to remember but hard to guess. Do not use 1234 or 1111.",
  pinsDifferent: "The two PINs are not the same.",
  consentTitle: "Before you start",
  consentText:
    "This app sends what you tell it to your care team: your pharmacist and your doctor. " +
    "They will read it and may call you. This app does not give medical advice. " +
    "In an emergency, call 911.",
  consentAgree: "I understand and I agree",
  createAccount: "Make my account",

  // home
  hello: (name: string) => `Hello, ${name}`,
  homeIntro: "What do you want to do?",
  myMedicines: "My medicines",
  howYouFeel: "Tell us how you feel",
  myReports: "My reports",
  callTeam: "Call my care team",
  signOut: "Sign out",
  emergencyBar: "Emergency? Call 911",

  // medicines
  medsTitle: "My medicines",
  medsIntro: "These are the medicines we have for you.",
  medsEmpty: "You have no medicines yet. Tap Add a medicine.",
  addMedicine: "Add a medicine",
  medName: "Medicine name",
  medNameHint: "Start typing. Pick from the list if you see it.",
  medDose: "How much? (like 500 mg). You can skip this.",
  checkedByTeam: "Checked by your care team",
  notCheckedYet: "Your care team will check this",
  stopMedicine: "I stopped taking this",
  stopConfirm: (name: string) => `Did you stop taking ${name}?`,
  yesStopped: "Yes, I stopped",
  stoppedMeds: "Medicines you stopped",
  alreadyOnList: "This medicine is already on your list.",
  talkBeforeStopping: "Talk to your doctor or pharmacist before you stop a medicine.",

  // check-in
  emergencyTitle: "First, are you having any of these right now?",
  emergencyHint: "Tap any that you have.",
  noneOfThese: "No, none of these",
  iHaveThis: "Yes, I have this",
  callNow: "Call 911 now",
  emergencyAfter: "We also sent a message to your care team.",
  picturesTitle: "How do you feel?",
  picturesHint: "Tap any that you feel. You can tap more than one.",
  iFeelFine: "I feel fine",
  stepNames: ["Safety", "How you feel", "Questions", "Send"],
  stepOf: (n: number, total: number) => `Step ${n} of ${total}`,
  tellUsMore: "Tell us more about how you feel",
  getHelp: "Yes, I have this. Get help",
  noMedsNote: "We do not have your medicines yet, so we will ask fewer questions. You can add them after.",
  addMedsAfter: "Add my medicines",
  somethingElse: "Something else",
  somethingElseHint: "Tell us in your own words. You can type, or tap Speak and talk.",
  speakInstead: "Speak",
  listening: "Listening… tap to stop",
  fromYourWords: "From your words we noted:",
  howBadFaces: { "Not too bad": "🙂", "Bad": "😟", "Very bad": "😣" } as Record<string, string>,
  questionOf: (n: number, total: number) => `Question ${n} of ${total}`,
  noMedsTitle: "We do not have your medicines yet",
  noMedsText: "Add your medicines first, so we can ask the right questions.",
  concernTitle: "Is there anything else you want to tell us?",
  concernHint: "You can skip this.",
  concernPlaceholder: "Type here, in your own words",
  helperTitle: "Is someone helping you fill this in?",
  helperPlaceholder: "Their name (you can skip this)",
  reviewTitle: "Check your answers",
  reviewIntro: "If this looks right, tap Send.",
  youFeel: "You said you feel:",
  youAnsweredYes: "You said yes to:",
  noProblems: "You said you have no problems.",
  yourWords: "Your words:",
  send: "Send to my care team",
  sending: "Sending…",
  thankYou: "Thank you",
  goHome: "Go to the home screen",

  // reports
  reportsTitle: "My reports",
  reportsEmpty: "You have not sent a report yet.",
  reportOn: (when: string) => `Sent ${when}`,
  messageFromTeam: "Message from your care team",
  noSymptoms: "No problems reported",
};

export type Strings = typeof en;
export const t: Strings = en;
