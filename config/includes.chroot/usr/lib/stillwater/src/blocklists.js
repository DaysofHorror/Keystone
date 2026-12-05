// Stillwater — built-in lists.
// Everything here can be extended from the Shield panel inside the browser.

// Whole sites that are news outlets. Subdomains are blocked too
// (e.g. "theguardian.com" also blocks "amp.theguardian.com").
const newsDomains = [
  // UK national
  'theguardian.com', 'guardian.co.uk', 'telegraph.co.uk', 'thetimes.co.uk', 'thetimes.com',
  'independent.co.uk', 'dailymail.co.uk', 'mailonline.co.uk', 'metro.co.uk', 'thesun.co.uk',
  'mirror.co.uk', 'express.co.uk', 'dailystar.co.uk', 'thedailystar.com', 'thedailystar.net', 'dailystar.com.lb', 'standard.co.uk', 'news.sky.com',
  'gbnews.com', 'gbnews.uk', 'ft.com', 'economist.com', 'newstatesman.com', 'spectator.co.uk',
  'thecanary.co', 'huffingtonpost.co.uk', 'huffpost.com', 'inews.co.uk', 'lbc.co.uk', 'talk.tv',
  'thenational.scot', 'morningstaronline.co.uk', 'novaramedia.com', 'unherd.com',
  'conservativehome.com', 'labourlist.org', 'order-order.com', 'politicshome.com',
  'opendemocracy.net', 'bylinetimes.com', 'private-eye.co.uk', 'theweek.co.uk', 'theweek.com',
  'cityam.com', 'thisismoney.co.uk', 'newsnow.co.uk', 'eveningstandard.co.uk', 'theneweuropean.co.uk',
  'pressgazette.co.uk', 'thecritic.co.uk', 'dailyexpress.co.uk', 'leftfootforward.org',
  // UK regional
  'manchestereveningnews.co.uk', 'liverpoolecho.co.uk', 'birminghammail.co.uk', 'walesonline.co.uk',
  'dailyrecord.co.uk', 'scotsman.com', 'heraldscotland.com', 'belfasttelegraph.co.uk',
  'yorkshirepost.co.uk', 'chroniclelive.co.uk', 'bristolpost.co.uk', 'nottinghampost.com',
  'leicestermercury.co.uk', 'kentonline.co.uk', 'lancs.live', 'lancashiretelegraph.co.uk',
  'boltonnews.co.uk', 'theboltonnews.co.uk', 'wigantoday.net', 'cheshire-live.co.uk', 'stokesentinel.co.uk',
  'examinerlive.co.uk', 'thestar.co.uk', 'yorkshireeveningpost.co.uk', 'hulldailymail.co.uk',
  'plymouthherald.co.uk', 'devonlive.com', 'cornwalllive.com', 'somersetlive.co.uk',
  'getsurrey.co.uk', 'mylondon.news', 'getreading.co.uk', 'coventrytelegraph.net',
  'derbytelegraph.co.uk', 'grimsbytelegraph.co.uk', 'lincolnshirelive.co.uk', 'eadt.co.uk',
  'edp24.co.uk', 'northernecho.co.uk', 'sunderlandecho.com', 'shieldsgazette.com',
  'pressandjournal.co.uk', 'eveningexpress.co.uk', 'thecourier.co.uk', 'glasgowlive.co.uk',
  'edinburghlive.co.uk', 'irishnews.com', 'newsletter.co.uk', 'oxfordmail.co.uk',
  'swindonadvertiser.co.uk', 'southerndailyecho.co.uk', 'dailyecho.co.uk', 'theargus.co.uk',
  'gazettelive.co.uk', 'teessidelive.co.uk', 'nottinghamshirelive.co.uk', 'birminghamlive.co.uk',
  // Ireland
  'irishtimes.com', 'independent.ie', 'thejournal.ie', 'irishexaminer.com', 'irishmirror.ie',
  'breakingnews.ie', 'newstalk.com',
  // USA
  'cnn.com', 'foxnews.com', 'foxbusiness.com', 'nbcnews.com', 'cbsnews.com', 'abcnews.go.com',
  'abcnews.com', 'msnbc.com', 'nytimes.com', 'washingtonpost.com', 'wsj.com', 'usatoday.com',
  'latimes.com', 'nypost.com', 'bloomberg.com', 'reuters.com', 'apnews.com', 'politico.com',
  'politico.eu', 'thehill.com', 'axios.com', 'npr.org', 'newsweek.com', 'time.com',
  'theatlantic.com', 'vox.com', 'slate.com', 'salon.com', 'breitbart.com', 'dailywire.com',
  'theblaze.com', 'newsmax.com', 'oann.com', 'motherjones.com', 'thedailybeast.com',
  'businessinsider.com', 'insider.com', 'cnbc.com', 'marketwatch.com', 'forbes.com',
  'chicagotribune.com', 'bostonglobe.com', 'sfchronicle.com', 'miamiherald.com',
  'washingtontimes.com', 'nationalreview.com', 'thenation.com', 'newrepublic.com',
  'rawstory.com', 'dailykos.com', 'drudgereport.com', 'theintercept.com', 'propublica.org',
  'semafor.com', 'thefp.com', 'mediaite.com', 'realclearpolitics.com', 'fivethirtyeight.com',
  'nationalpost.com', 'dailycaller.com', 'thegatewaypundit.com', 'zerohedge.com',
  'cnsnews.com', 'upi.com', 'csmonitor.com', 'courthousenews.com', 'thedispatch.com',
  // International
  'aljazeera.com', 'aljazeera.net', 'france24.com', 'dw.com', 'euronews.com', 'rt.com',
  'sputniknews.com', 'sputnikglobe.com', 'cgtn.com', 'scmp.com', 'timesofindia.indiatimes.com',
  'ndtv.com', 'hindustantimes.com', 'indianexpress.com', 'thehindu.com', 'smh.com.au', 'theage.com.au',
  'news.com.au', 'theaustralian.com.au', 'globalnews.ca', 'thestar.com', 'theglobeandmail.com',
  'nzherald.co.nz', 'stuff.co.nz', 'rnz.co.nz', 'theconversation.com', 'timesofisrael.com',
  'jpost.com', 'haaretz.com', 'kyivindependent.com', 'kyivpost.com', 'themoscowtimes.com',
  'lemonde.fr', 'spiegel.de', 'bild.de', 'elpais.com', 'corriere.it', 'japantimes.co.jp',
  'straitstimes.com', 'bangkokpost.com', 'arabnews.com', 'middleeasteye.net', 'trtworld.com',
  'globaltimes.cn', 'xinhuanet.com', 'tass.com', 'tass.ru', 'ukrinform.net', 'meduza.io',
  // Aggregators
  'news.google.com', 'news.yahoo.com', 'uk.news.yahoo.com', 'flipboard.com', 'ground.news',
  'allsides.com', 'newsbreak.com', 'smartnews.com', 'feedly.com', 'inoreader.com',
  'apple.news', 'squawker.org', 'theweek.co.uk', 'newser.com', 'memeorandum.com',
];

// Sites that have good non-news content, so only their news sections are blocked.
// Format: host/path  (matches that path and everything under it)
const newsPaths = [
  'bbc.co.uk/news', 'bbc.com/news', 'bbc.co.uk/sounds/category/news',
  'itv.com/news', 'channel4.com/news', 'channel5.com/news',
  'rte.ie/news', 'abc.net.au/news', 'cbc.ca/news', 'sbs.com.au/news',
  'msn.com/en-gb/news', 'msn.com/en-us/news', 'msn.com/en-gb/money', 'msn.com/en-us/money',
  'yahoo.com/news', 'uk.yahoo.com/news', 'yahoo.co.uk/news', 'finance.yahoo.com/news',
  'bing.com/news', 'pbs.org/newshour', 'pbs.org/frontline', 'aol.com/news', 'aol.co.uk/news',
  'reddit.com/r/news', 'reddit.com/r/worldnews', 'reddit.com/r/politics', 'reddit.com/r/ukpolitics',
  'reddit.com/r/unitedkingdom', 'reddit.com/r/europe', 'reddit.com/r/ukraine',
  'reddit.com/r/ukrainewarvideoreport', 'reddit.com/r/combatfootage', 'reddit.com/r/economics',
  'reddit.com/r/conservative', 'reddit.com/r/politicalhumor', 'reddit.com/r/inthenews',
  'reddit.com/r/ukpersonalfinance/news', 'reddit.com/r/geopolitics', 'reddit.com/r/neutralpolitics',
  'reddit.com/r/israel', 'reddit.com/r/palestine', 'reddit.com/r/breakingnews',
  'youtube.com/@bbcnews', 'youtube.com/@skynews', 'youtube.com/@gbnews', 'youtube.com/@cnn',
  'youtube.com/@foxnews', 'youtube.com/@itvnews', 'youtube.com/@channel4news', 'youtube.com/@lbc',
  'youtube.com/@aljazeeraenglish', 'youtube.com/@guardiannews', 'youtube.com/@telegraph',
  'youtube.com/@talktv', 'youtube.com/@nbcnews', 'youtube.com/@abcnews', 'youtube.com/@cbsnews',
  'youtube.com/@msnbc', 'youtube.com/@reuters', 'youtube.com/@associatedpress',
  'youtube.com/@france24_en', 'youtube.com/@dwnews', 'youtube.com/@wionews',
  'youtube.com/feed/news_destination', 'youtube.com/channel/uczfdd2txgm6upisyx-1ibda',
];

// Search engine "News" tabs.  host regex + query param
const newsQueries = [
  { host: /(^|\.)google\.[a-z.]+$/, param: 'tbm', value: 'nws' },
  { host: /(^|\.)google\.[a-z.]+$/, param: 'tbs', value: 'nws:1' },
  { host: /(^|\.)google\.[a-z.]+$/, param: 'udm', value: '12' },
  { host: /(^|\.)duckduckgo\.com$/, param: 'ia', value: 'news' },
  { host: /(^|\.)duckduckgo\.com$/, param: 'iar', value: 'news' },
  { host: /(^|\.)search\.brave\.com$/, path: '/news' },
  { host: /(^|\.)ecosia\.org$/, path: '/news' },
];

// Ads & trackers (blocked for page resources only, never for pages you visit).
const adDomains = [
  'doubleclick.net', 'googlesyndication.com', 'googleadservices.com', 'adservice.google.com',
  'adservice.google.co.uk', 'pagead2.googlesyndication.com', 'google-analytics.com',
  'adnxs.com', 'criteo.com', 'criteo.net', 'taboola.com', 'outbrain.com', 'amazon-adsystem.com',
  'scorecardresearch.com', 'quantserve.com', 'quantcount.com', 'moatads.com', 'adsrvr.org',
  'rubiconproject.com', 'pubmatic.com', 'openx.net', 'casalemedia.com', 'teads.tv',
  'smartadserver.com', 'hotjar.com', 'yieldmo.com', 'sharethrough.com', '33across.com',
  'indexww.com', 'media.net', 'adform.net', 'serving-sys.com', 'zedo.com', 'revcontent.com',
  'mgid.com', 'bidswitch.net', 'contextweb.com', 'lijit.com', 'sovrn.com', 'gumgum.com',
  'tremorhub.com', 'spotxchange.com', 'spotx.tv', 'advertising.com', 'adcolony.com',
  'chartbeat.com', 'chartbeat.net', 'newrelic.com', 'nr-data.net', 'mathtag.com',
  'demdex.net', 'everesttech.net', 'krxd.net', 'bluekai.com', 'exelator.com', 'crwdcntrl.net',
  'agkn.com', 'rlcdn.com', 'tapad.com', 'adsafeprotected.com', 'doubleverify.com',
  'ads-twitter.com', 'ads.linkedin.com', 'analytics.tiktok.com', 'adroll.com', 'zemanta.com',
  'popads.net', 'propellerads.com', 'exoclick.com', 'trafficjunky.net', 'juicyads.com',
  'onesignal.com', 'pushcrew.com', 'clarity.ms', 'mouseflow.com', 'fullstory.com',
];

// Topic filters — these hide HEADLINES, LINKS, VIDEOS and POSTS on any site
// (YouTube, Reddit, Google results, X, Facebook…). They never touch the body of
// a page you chose to open. A trailing * means "any ending" (elect* = election, elections, elected…).
const topics = {
  politics: {
    label: 'Politics',
    desc: 'Elections, parties, politicians, government rows',
    words: [
      'politics', 'political', 'politician*', 'election*', 'general election', 'by-election*',
      'parliament*', 'prime minister', 'pm starmer', 'starmer', 'sunak', 'farage', 'badenoch',
      'reform uk', 'tory', 'tories', 'conservative party', 'labour party', 'labour government',
      'lib dem*', 'liberal democrat*', 'snp', 'westminster', 'downing street', 'no 10', 'number 10',
      'chancellor', 'rachel reeves', 'home secretary', 'foreign secretary', 'shadow cabinet', 'cabinet minister',
      'trump', 'biden', 'kamala', 'harris administration', 'vance', 'republican*', 'democrat*', 'gop',
      'congress', 'senate', 'senator*', 'white house', 'kremlin', 'putin', 'zelensky*', 'zelenskyy',
      'netanyahu', 'macron', 'brexit', 'referendum', 'ballot*', 'polling station*', 'opinion poll*',
      'campaign trail', 'manifesto*', 'impeach*', 'mp says', 'mps vote', 'mps', 'the government',
      'govt', 'policy u-turn', 'u-turn', 'immigration', 'migrant*', 'asylum', 'small boats', 'deport*',
      'far-right', 'far right', 'far-left', 'woke', 'maga', 'leftist*', 'right-wing', 'left-wing',
      'protest*', 'riot*', 'pmqs', 'prime minister\'s questions', 'select committee', 'hung parliament',
      'supreme court', 'executive order*', 'state of the union', 'electoral', 'voter*', 'vote*',
      'geopolitic*', 'diplomat*', 'sanction*', 'un security council', 'g7 summit', 'g20 summit', 'nato summit',
    ],
  },
  war: {
    label: 'War & conflict',
    desc: 'Wars, attacks, military, terrorism',
    words: [
      'war', 'wartime', 'warfare', 'war crime*', 'warzone', 'airstrike*', 'air strike*', 'missile*',
      'invasion', 'invade*', 'ceasefire', 'cease-fire', 'troops', 'soldier* killed', 'military',
      'army', 'gaza', 'israel*', 'hamas', 'hezbollah', 'houthi*', 'iran', 'iranian', 'ukraine',
      'ukrainian*', 'russia', 'russian*', 'nato', 'bombing*', 'bombed', 'bombard*', 'drone strike*',
      'drone attack*', 'casualt*', 'hostage*', 'genocide', 'terror', 'terrorism', 'terrorist*',
      'frontline', 'front line', 'shelling', 'nuclear threat', 'nuclear weapon*', 'warhead*',
      'conflict', 'insurgen*', 'militant*', 'massacre*', 'atrocit*', 'occupation', 'occupied territor*',
      'west bank', 'idf', 'kyiv', 'moscow', 'crimea', 'donbas', 'kharkiv', 'sudan', 'syria*',
      'yemen', 'taiwan strait', 'north korea*', 'ballistic', 'artillery', 'refugee*', 'world war',
      'ww3', 'wwiii', 'conscription', 'mobilis*', 'mobiliz*', 'defence secretary', 'pentagon',
    ],
  },
  money: {
    label: 'Money worries',
    desc: 'Cost of living, debt, inflation, economy',
    words: [
      'cost of living', 'cost-of-living', 'inflation', 'interest rate*', 'rate rise*', 'rate cut*',
      'recession', 'national debt', 'debt crisis', 'debt', 'energy bill*', 'energy price cap', 'price cap',
      'mortgage rate*', 'mortgage misery', 'unemployment', 'layoff*', 'job cuts', 'redundanc*',
      'stock market crash', 'market crash', 'crash fears', 'tariff*', 'austerity', 'benefit cuts',
      'welfare cuts', 'price rise*', 'prices soar', 'soaring prices', 'economy', 'economic*',
      'economist*', 'ftse', 'dow jones', 'nasdaq', 's&p 500', 'bank of england', 'federal reserve',
      'the fed', 'imf', 'gdp', 'stagflation', 'tax rise*', 'tax hike*', 'budget black hole',
      'spending review', 'autumn budget', 'spring budget', 'spring statement',
      'bankrupt*', 'insolven*', 'goes into administration', 'food bank*', 'poverty', 'bills soar', 'bill shock',
      'pension*', 'state pension', 'council tax', 'rent rise*', 'housing crisis', 'homeless*',
      'strike action', 'strikes', 'walkout*', 'pay dispute', 'shrinkflation', 'cost crisis',
    ],
  },
  doom: {
    label: 'Crime & disasters',
    desc: 'Murders, attacks, disasters, tragedies',
    words: [
      'murder*', 'stabbing*', 'stabbed', 'shooting*', 'gunman', 'gunmen', 'shot dead', 'killed',
      'killing*', 'dead after', 'found dead', 'death toll', 'dies after', 'died after', 'fatal*',
      'earthquake*', 'tsunami*', 'wildfire*', 'hurricane*', 'tornado*', 'pandemic', 'outbreak*',
      'epidemic', 'terror attack*', 'mass shooting*', 'manhunt', 'arrested', 'charged with',
      'jailed', 'sentenced', 'court hears', 'murder trial', 'inquest', 'tragedy', 'tragic', 'horror crash',
      'plane crash*', 'disaster*', 'catastroph*', 'heatwave', 'climate crisis', 'climate emergency',
      'extreme weather', 'flood warning*', 'flooding', 'missing person', 'abduct*', 'kidnap*',
      'paedophile*', 'pedophile*', 'rapist*', 'assault*', 'scandal*', 'cover-up', 'crisis',
    ],
  },
  brands: {
    label: 'News channels',
    desc: 'Videos & posts from news brands anywhere',
    words: [
      'bbc news', 'sky news', 'gb news', 'cnn', 'fox news', 'itv news', 'channel 4 news', 'lbc',
      'talktv', 'al jazeera', 'reuters', 'associated press', 'nbc news', 'abc news', 'cbs news',
      'msnbc', 'newsnight', 'question time', 'good morning britain', 'piers morgan uncensored',
      'breaking news', 'breaking:', 'live updates', 'latest news', 'news live', 'live news',
      'news at ten', 'news at six', 'daily mail', 'the guardian', 'the telegraph', 'daily mirror',
      'daily express', 'politico', 'newsweek', 'new york times', 'washington post', 'world news',
      'uk news', 'us news', 'news headlines', 'news update', 'news bulletin', 'press conference',
      'developing story',
    ],
  },
};

// Phrases that are fine even though they contain a filtered word.
// Add your own in the Shield panel (games, films, hobbies…).
const defaultExceptions = [
  'star wars', 'gears of war', 'god of war', 'warhammer', 'war thunder', 'world of warcraft',
  'warcraft', 'warframe', 'battlefield', 'call of duty', 'war of the worlds', 'console wars',
  'cold war (game)', 'tug of war', 'pillow fight', 'army of two', 'clone wars', 'robot wars',
  'bake off', 'storage wars', 'red dead', 'flood fill', 'fatal frame', 'fatal fury',
  'killed it', 'killing it',
  'murder mystery', 'murder mysteries', 'cluedo', 'agatha christie', 'sherlock', 'victorian',
  'edmund cryer', 'jack the ripper', 'vote for your favourite', 'upvote*', 'downvote*',
  'pc crash', 'game crash', 'app crash', 'crisis core',
  'russian doll', 'iron man', 'debt-free', 'save money', 'money saving', 'frugal',
];

module.exports = { newsDomains, newsPaths, newsQueries, adDomains, topics, defaultExceptions };
