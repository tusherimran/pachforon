# পাঁচফোড়ন ওয়েবসাইট

বরুড়ার পাঁচফোড়ন রেস্টুরেন্টের অর্ডার ওয়েবসাইট: https://pachforon.web.app

ওয়েবসাইট Firebase হোস্টিংয়ে চলে। মেনু আর অর্ডারের সার্ভার Google Apps Script
আর Google Sheet-এ, এই রিপোতে শুধু ওয়েবসাইটের ফাইল আর ছবি সিঙ্কের ব্যবস্থা।

## ছবি সিঙ্ক কীভাবে চলে

অ্যাডমিন অ্যাপ থেকে ছবি আপলোড দিলে ছবি প্রথমে Google Drive-এ যায়,
ওয়েবসাইট তখন Drive লিংক থেকেই ছবি দেখায়। GitHub Actions প্রতি 10 মিনিটে
`sync-images.py` চালায়। নতুন ছবি পেলে সেটি নামিয়ে ছোট মাপে WebP করে
`public/assets` ফোল্ডারে রাখে, `public/index.html` এর ম্যাপিং হালনাগাদ করে,
Firebase হোস্টিংয়ে deploy করে, তারপর বদলে যাওয়া ফাইল এই রিপোতে commit
করে রাখে। এরপর ওই ছবি Firebase থেকে দ্রুত লোড হয়। খাবার বা ছবি ডিলিট
করলে পুরনো ফাইলও সরে যায়।

বদল না থাকলে deployও হয় না, commitও হয় না। হাতে চালাতে চাইলে GitHub-এ
Actions ট্যাবে গিয়ে "ছবি সিঙ্ক ও Firebase deploy" বেছে Run workflow চাপুন।

## একবারের সেটআপ: Firebase Secret

Deploy-এর জন্য Firebase সার্ভিস অ্যাকাউন্টের চাবি GitHub Secret-এ রাখতে হয়।
চাবি কখনো কোডে বা রিপোতে রাখা যাবে না।

1. Firebase Console-এ panchforon-5b377 প্রজেক্ট খুলুন।
2. Project settings, তারপর Service accounts ট্যাবে যান।
3. Generate new private key চেপে JSON ফাইলটি নামান।
4. ওই সার্ভিস অ্যাকাউন্টকে হোস্টিং deploy-এর অনুমতি দিন। Google Cloud
   Console-এর IAM পেজে গিয়ে ওই অ্যাকাউন্টে Firebase Hosting Admin
   (roles/firebasehosting.admin) ভূমিকা যোগ করুন।
5. GitHub রিপোতে Settings, তারপর Secrets and variables, তারপর Actions।
6. New repository secret চাপুন। নাম দিন FIREBASE_SERVICE_ACCOUNT, আর
   মানের জায়গায় নামানো JSON ফাইলের পুরো লেখা বসিয়ে দিন।
7. নামানো JSON ফাইলটি নিজের কাছে নিরাপদে রাখুন বা মুছে ফেলুন, রিপোতে
   তুলবেন না।

সহজ বিকল্প: কম্পিউটারে firebase-tools বসিয়ে রিপোর ফোল্ডারে
`firebase init hosting:github` চালালে Firebase নিজেই সার্ভিস অ্যাকাউন্ট
বানিয়ে Secret বসিয়ে দেয়। তখন Secret-এর নাম আলাদা হতে পারে, সেক্ষেত্রে
`.github/workflows/sync-images.yml` ফাইলে FIREBASE_SERVICE_ACCOUNT নামটি
বদলে ওই নাম বসাতে হবে।

## খরচের কথা

রিপো public হলে GitHub Actions ফ্রি, প্রতি 10 মিনিটে চালানোতেও টাকা লাগে
না। রিপো private হলে মাসে ফ্রি মিনিটের সীমা আছে, প্রতি 10 মিনিটের রানে
সেই সীমা পার হয়ে যেতে পারে। এই রিপোতে কোনো PIN, পাসওয়ার্ড বা গোপন চাবি
নেই, ওয়েবসাইটের কোড এমনিতেই সবার ব্রাউজারে যায়, তাই public রাখাই ভালো।

GitHub-এর নিয়ম: public রিপোতে 60 দিন কোনো কাজ না হলে শিডিউল বন্ধ হয়ে
যায়, Actions ট্যাব থেকে আবার চালু করা যায়। শিডিউলের রান মাঝে মাঝে কয়েক
মিনিট দেরিতে শুরু হতে পারে।

## ফাইলগুলো

- `public/index.html` ওয়েবসাইটের পুরো পেজ
- `public/assets/` ডিফল্ট ছবি আর সিঙ্ক হওয়া আপলোড করা ছবি
- `sync-images.py` ছবি সিঙ্কের স্ক্রিপ্ট
- `firebase.json`, `.firebaserc` Firebase হোস্টিংয়ের সেটিং
- `.github/workflows/sync-images.yml` অটো সিঙ্ক ও deploy

## নিজে বদল করতে চাইলে

ওয়েবসাইটের লেখা বা ডিজাইন বদলালে `public/index.html` বদলে commit করে
push করুন, তারপর Actions থেকে workflow হাতে চালান, অথবা কম্পিউটার থেকে
`firebase deploy --only hosting --project panchforon-5b377` চালান।
সংখ্যা সবসময় ইংরেজি অঙ্কে লিখুন, ওয়েবসাইটে দেখা যায় এমন লেখায় হাইফেন
রাখবেন না। মেনু, দাম, কুপন, ডেলিভারি মোড এসব অ্যাডমিন অ্যাপ থেকে বদলায়,
এই রিপো থেকে নয়।

## অ্যাডমিন অ্যাপ আপডেট

Firebase হোস্টিং APK ফাইল নেয় না, তাই অ্যাডমিন অ্যাপের APK এই রিপোর
`app/PachforonAdmin.apk` ফাইলে থাকে, `public` ফোল্ডারের বাইরে, যাতে
ওয়েবসাইট deploy এ এটি না যায়। ওয়েবসাইটে শুধু
`public/app/app-update.json` থাকে, তাতে সর্বশেষ সংস্করণের নম্বর আর
এই APK এর raw লিংক থাকে। অ্যাপ ওই JSON দেখে নতুন সংস্করণ বুঝে
নোটিফিকেশন দেয়, চাপ দিলে এখান থেকে ডাউনলোড করে ইনস্টল খোলে।

নতুন সংস্করণ দিতে হলে নতুন APK দিয়ে `app/PachforonAdmin.apk`
বদলে দিন আর `public/app/app-update.json` এ versionCode বাড়িয়ে দিন,
তারপর দুটোই push করুন আর ওয়েবসাইট deploy করুন।
