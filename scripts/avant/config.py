"""Addresses, endpoints and constants. Every contract address comes from Avant's own docs:
https://docs.avant.capital/security/contract-addresses, /security/reserve-fund and
/yield-strategies-and-revenue/strategy-addresses (read 2026-12-23)."""

LLAMA_FEES = "https://api.llama.fi/summary/fees/avant-protocol"
LLAMA_FEES_USD = "https://api.llama.fi/summary/fees/avant-avusd"
LLAMA_TVL = "https://api.llama.fi/protocol/avant-protocol"
LLAMA_PRICE = "https://coins.llama.fi/prices/historical/"
AVANT_TVL = "https://app.avantprotocol.com/api/tvl"
AVANT_METRICS = "https://app.avantprotocol.com/api/metrics/"
HORIZON = "https://horizon.stellar.org/assets?asset_code=savUSD&asset_issuer=GBCSESJONU4FJGIRC4UTDHQFE43IL4U4I4HP5JKPKAJVNMQO76672MJJ"
CURVE = "https://api.curve.finance/v1/getPools/all/ethereum"
MORPHO_API = "https://blue-api.morpho.org/graphql"            # discovery of new market ids only; positions are read onchain

# name: chain id, RPC endpoints as (url, seconds between requests). All keyless. Every endpoint must serve old state.
CHAINS = {
    "avax": {"id": 43114, "name": "Avalanche", "rpc": [("https://43114.rpc.thirdweb.com", 0.4), ("https://avalanche.gateway.tenderly.co", 0.7),
                                                       ("https://avalanche.api.onfinality.io/public/ext/bc/C/rpc", 0.7), ("https://api.avax.network/ext/bc/C/rpc", 1.2)]},
    "eth": {"id": 1, "name": "Ethereum", "rpc": [("https://1.rpc.thirdweb.com", 0.4), ("https://ethereum-public.nodies.app", 0.6),
                                                 ("https://eth.drpc.org", 1.2), ("https://mainnet.gateway.tenderly.co", 1.2)]},
    "ink": {"id": 57073, "name": "Ink", "rpc": [("https://rpc-gel.inkonchain.com", 0.3), ("https://rpc-qnd.inkonchain.com", 0.3)]},
    "base": {"id": 8453, "name": "Base", "rpc": [("https://8453.rpc.thirdweb.com", 0.4), ("https://mainnet.base.org", 0.6), ("https://base.gateway.tenderly.co", 0.8)]},
    "monad": {"id": 143, "name": "Monad", "rpc": [("https://rpc.monad.xyz", 0.3), ("https://143.rpc.thirdweb.com", 0.4)]},
    "bera": {"id": 80094, "name": "Berachain", "rpc": [("https://rpc.berachain.com", 0.4), ("https://80094.rpc.thirdweb.com", 0.5)]},
    "linea": {"id": 59144, "name": "Linea", "rpc": [("https://rpc.linea.build", 0.4), ("https://59144.rpc.thirdweb.com", 0.5)]},
    "bnb": {"id": 56, "name": "BNB Chain", "rpc": [("https://bsc.api.pocket.network", 0.5), ("https://bsc-mainnet.public.blastapi.io", 0.5), ("https://56.rpc.thirdweb.com", 0.4)]},
    "katana": {"id": 747474, "name": "Katana", "rpc": [("https://rpc.katana.network", 0.4), ("https://747474.rpc.thirdweb.com", 0.5)]},
    "megaeth": {"id": 4326, "name": "MegaETH", "rpc": [("https://mainnet.megaeth.com/rpc", 0.4)]},
    "plasma": {"id": 9745, "name": "Plasma", "rpc": [("https://rpc.plasma.to", 0.4), ("https://9745.rpc.thirdweb.com", 0.4)]},
    "sei": {"id": 1329, "name": "Sei", "rpc": [("https://sei-evm-rpc.publicnode.com", 0.4), ("https://sei.api.pocket.network", 0.5), ("https://evm-rpc-sei.stingray.plus", 0.5),
                                             ("https://evm-rpc.sei-apis.com", 0.6), ("https://1329.rpc.thirdweb.com", 0.6)]},
    "arb": {"id": 42161, "name": "Arbitrum", "rpc": [("https://arb-one.api.pocket.network", 0.4), ("https://arbitrum-one-public.nodies.app", 0.5), ("https://42161.rpc.thirdweb.com", 0.4)]},
    "robinhood": {"id": 4663, "name": "Robinhood Chain", "rpc": [("https://robinhood.drpc.org", 0.8), ("https://rpc.mainnet.chain.robinhood.com", 0.6)]},
}
# nodes that answer eth_getLogs over a wide range without a key, and the first block of the oldest token on each chain
LOG_RPC = {
    "avax": {"range": 20000, "workers": 6, "first": 53120573, "rpc": [("https://avalanche.gateway.tenderly.co", 0.45), ("https://avalanche-c-chain-rpc.publicnode.com", 0.45)]},
    "eth": {"range": 10000, "workers": 5, "first": 23115000, "rpc": [("https://rpc.mevblocker.io", 0.35)]},
    "ink": {"range": 18000, "workers": 3, "first": 52554000, "rpc": [("https://ink.gateway.tenderly.co", 0.5)]},
}
ROUTESCAN = "https://api.routescan.io/v2/network/mainnet/evm/{id}/etherscan/api"
ROUTESCAN_HOLDERS = "https://api.routescan.io/v2/network/mainnet/evm/{id}/erc20/{token}/holders?limit=1&count=true"
BLOCKSCOUT = {"ink": "https://explorer.inkonchain.com", "eth": "https://eth.blockscout.com"}

FEED_BTC = "0x2779d32d5166baaa2b2b658333ba7e6ec0c65743"        # Chainlink BTC / USD on Avalanche
FEED_ETH = "0x976b3d034e162d8bd72d6b9c989d545b839003b0"        # Chainlink ETH / USD on Avalanche

# One entry per product family. `chain` is the native chain: supply is counted there once, bridged copies are never added.
FAMS = {
    "avUSD": {
        "chain": "avax", "unit": "USD", "api": "avusd", "start": "2024-11-15", "junior_start": "2025-06-27",
        "names": ["avUSD", "savUSD", "avUSDx"],
        "base": "0x24de8771bc5ddb3362db529fc3358f2df3a0e346", "senior": "0x06d47f3fb376649c3a9dafe069b3d6e35572219e",
        "junior": "0xdd1cdfa52e7d8474d434cd016fd346701db6b3b9", "silo": "0xf2af724f421b072d5c07c68a472ef391ef47bcbd",
        "mint": "0xcb43139e90f019624e3b76c56fb05394b162a49c", "price": "0x7b4e8103bddd5bca79513fda22892bee53ba9777",
        "req": ["0x74d2df56bf72b191a2a759255403c373d20cd1ae", "0x4c129d3aa27272211d151ca39a0a01e4c16fc887"],
        "locks": {"base": ["0xd4fe4186c4a7b089eb849d57b43c5f6a3d3bccbe"],
                  "senior": ["0x8fcc42c414e29e8e3dbfa1628cf45e8ed80c999d", "0x3524609c4d8111d45afc912bf1e1270cd5a1bd85", "0x465eb8613fd6aab041ad92eef2abe72b2ae7e167"],
                  "junior": ["0x89541ce9940dfa3add6d6dc2e20e3f743075dff5"]},
        "reserve": "0xd98e1faf532b9c481c56741ab3ac47ec18d8f43a",
        "wallets": ["0x020c5bb0d81b8cf539ca06364ece4a41631995b4", "0x887fd380c1e4cc28e119917015fe7fb0062c5d67", "0xb2e193a469d73634b116810d647960ad00db321d",
                    "0x1ae4190c55c2986130694af6998a94126c0685cd", "0xc29ff89a2de0c0e8a358a933a8b00692cde452b5", "0xc1d023141ad6935f81e5286e577768b75c9ff8eb",
                    "0x5b53358eca5790fa4c268ad6813386b3a86549c7", "0xfbbf1826aba90704a2167d2eb4a7a9d83a8de9c7", "0x1dff1e9968222aa6c66bf402bac2c3fe5ed13f76",
                    "0x3207363359ca0c11d11073ad48301e8c958b7910", "0x7bee8d37fba61a6251a08b957d502c56e2a50fab", "0x920eefbcf1f5756109952e6ff6da1cab950c64d7",
                    "0xd2305803ca7821e4e5c3bcaed366ad7de9f13739", "0xe5971fd226433d5d3a926c9fc99bbdd1e5953146", "0xc2d2c22f54c9fae2456b6e7f7fbdc240e1898da1",
                    "0xacabc577f359e4af4dd057af56de5a576ba9bd82", "0xd2fb3766a7d191affaa8ab5c40b6a67007aa3a5d", "0xc468315a2df54f9c076bd5cfe5002ba211f74ca6",
                    "0x33a4866bffc90791e65da0d339eddcae3d9ce9f9", "0x3bbcb84fcde71063d8c396e6c54f5dc3d19ee0ec", "0xe90b0bcc95f3079791621d28d9072bdb7a38b8d2",
                    "0xd98e1faf532b9c481c56741ab3ac47ec18d8f43a", "0xdf0c2f9a16a4d8c837c89c07edf1174af995002c"],
        "junior_wallets": ["0xfcc1ab0aef7e92eef7acddbf187acdd227aac081", "0xfc6e0c2026da9404727d0a2231835dcb44f5155f", "0xaa0d9205ae55dcf6321df019da9265b12ba41a7f",
                           "0xd1b366727b30d996b81018bb31ec37f64ed8ad28", "0x84e4f5e0943dfae05b5c9f2f2e397664a84ae0f0", "0x48af98f397f6dcb4d88b6efc152ae1814ea2eb37",
                           "0x8225e49f05039326d0facb36e5cf10fb052839cf", "0x43fab094fd6d47a9daec41d74e1a627957561da0"]},
    "avBTC": {
        "chain": "avax", "unit": "BTC", "api": "avbtc", "start": "2025-04-30", "junior_start": "2025-08-09",
        "names": ["avBTC", "savBTC", "avBTCx"],
        "base": "0xfd2c2a98009d0cbed715882036e43d26c4289053", "senior": "0x649342c6bff544d82df1b2ba3c93e0c22cdeba84",
        "junior": "0xa7c10c510df4b1702e1f36451dd29d7c3edc760c", "silo": "0x8764d4009b213e41c0bb295fe143bea5ff91867b",
        "mint": "0x58c32c34fd4ae48a7d45ec4b3c940b41d676cc04", "price": "0x40b418cf176731089b2537d027a14c78a86f2166",
        "req": ["0xbb4685b334988af9579c772a3df5949e0b5d3c4a", "0x5f0aef33a03bf0028fc46dddd4a86ee3d29e2972"],
        "locks": {"base": ["0x5684b0455837d41e47260a31bd954be72c935e32"], "senior": ["0x9e3021cedd853c63cba44e8a351ea807fd116e7c"],
                  "junior": ["0xc178a94c9c872c101b6dd3c6fc495c99b79e3db5"]},
        "reserve": "0x94963a9497eaa4172889d244c62f20dedeeea2a1",
        "wallets": ["0x95d78ee506c616e88adb7b6e4517f40c888d6b78", "0x1491b385d4f80c524540b05a080179e5550ab0f9", "0x9d272e3b0eafbc171c75def5fe3952858f7e06aa",
                    "0x570cb467da953e7566025072357af4f025b14b7f", "0xeff0c30ca75733b8a3a47e5651042496dbd9107d", "0xadf0b8c7cb229caf8aa607fecdfe1c010cf7552e",
                    "0x82aecb6da5729b9d1978618922ee9c9ba96c39a4", "0xb2e31e50f5682023488b088817d5941176dcc394", "0xdce3d16e0be9689bb7ec449cc1a1a257399dce44",
                    "0x87e1dd7cc15c81af70bbed82ebe89ecdd68d53f2", "0x94963a9497eaa4172889d244c62f20dedeeea2a1"],
        "junior_wallets": ["0xc243c882a068c436ef4093832baebdd9bf9933cd", "0xc8fc3ff83479b78e21a989807fb10d0e3d840ddf"]},
    "avETH": {
        "chain": "eth", "unit": "ETH", "api": "aveth", "start": "2025-08-11", "junior_start": "2025-08-12",
        "names": ["avETH", "savETH", "avETHx"],
        "base": "0x9469470c9878bf3d6d0604831d9a3a366156f7ee", "senior": "0xda06ee2dacf9245aa80072a4407debdea0d7e341",
        "junior": "0x2e8b7190ee84e7ac757ddff42ba14d4eae24b865", "silo": "0x1a3e690b6ebc3013a89e922167570b2684d238e8",
        "mint": "0x09becf6e5e297825d19aa14ed6081a03524532d7", "price": "0x985b5ef57dbe19b4ee1ed43b9adeb1a61f2f6f23",
        "req": ["0x9362b7986e162e99e5d28969214e5797682d7a39", "0xb8ce3a51233299f1abadc84e78820cca457f413a"],
        "locks": {"base": ["0xbd09e8846b9dbda54ef386bd9ef3bbd15add50ee"], "senior": ["0x43f47a434dadd5a122c42e49378365cca949fa54"],
                  "junior": ["0x18d3ebcef1074f30aba5da3951ff1a87b30b6ec1"]},
        "reserve": "0x4a6f696a6f921921dc959d19e911a2034063cfda",
        "wallets": ["0x7c0756a00bb3336a487c9995d2c3ace3b234ab70", "0x564b58a82e656202541c47616fdca6d2e5ded968", "0x7823bf8c30b8aa7b34348fb7ddc07738330517c4",
                    "0x903940d61bffdf3257a5c39dfc2fcce523024f36", "0x6cc60a0b57bc882a0471980d0e2d4ad7ddf3c4bd", "0xd0f02713d9905d4f08512f3305eee1cac47d6ac9",
                    "0x9709ba9810ca7934956f6149b2546df04fb1d65f", "0x4a6f696a6f921921dc959d19e911a2034063cfda"],
        "junior_wallets": ["0xdd71cdd615f677e98c604bff5679294cc7a6089b", "0x29b091b0b70d24fed3bec3f511b92cc54307c0f6"]},
    "avkBTC": {
        "chain": "ink", "unit": "BTC", "api": "avkbtc", "start": "2026-08-06", "junior_start": "2026-08-07",
        "names": ["avkBTC", "savkBTC", "avkBTCx"],
        "base": "0x8c4774fc52477fe4bdb46a5189bfecca64bad5f2", "senior": "0x4cb97da6f8a9f9371a33a78df9b1968c61f141cf",
        "junior": "0x41b44772b8835b46dcd16242d60993922b23f118", "silo": "0x513c51dc4e27938193aae264c320b441b76d10c1",
        "mint": "0xdd1389fed934314091a3d2db479f6253de8a4b8f", "price": "0x5a033e09f82f0301110f6b33254c2e85d5cbc2ca",
        "req": ["0x75778818c91b1029330d8cbd47230ef4ee204152"],
        "locks": {"base": [], "senior": ["0x519a644872a4acc13c5a18515018403e476616b0", "0xe0bcfd4b7a6c47f215c4e4d1209532ff67a3ea08"], "junior": []},
        "reserve": None,                                       # covered by the BTC reserve fund, per the docs
        "wallets": ["0x70da7350a6972bb5e871e043b08bf6084433c926", "0x0b3fadef84ea8877ca3c898133b4056950b75ec5", "0x0c1bcce4d22d803e65f04797ffc4ddcef6aae252"],
        "junior_wallets": ["0xebb8261a0019a8bd9786c305356af12c536ceaf8", "0x1ff9a092ebea7f9383cf000202b9c235ea9fda7f"]},
}

# Bridged copies: token -> {chain: address}. Used for the lock check and for where the tokens are used, never for supply.
BRIDGED = {
    "avUSD": {"base": "0x3af90fda10fc6509df55e959548b1ed3bc3cfa00", "bera": "0xbca138ded469f5063589bfdfdd4bc68eb1c3f252", "eth": "0xf4c13d631450de6b12a19829e37c8e2826891dc4",
              "linea": "0x37c44fc08e403efc0946c0623cb1164a52ce1576", "monad": "0x0d9d741fe423cd5419e4bcb6cb2ffa87afa93ba4"},
    "savUSD": {"base": "0xa6ef20fe18cd529ca15a8a53a29d1832b1f848ff", "bera": "0xa744fe3688291ac3a4a7ec917678783ad9946a1e", "bnb": "0x14063733875204b35d20d5fc52c7b5569ad00335",
               "eth": "0xb8d89678e75a973e74698c976716308abb8a46a4", "katana": "0xb9827268ebcc4ea7b105cfc787a92c612629a3f1", "linea": "0x5c247948fd58bb02b6c4678d9940f5e6b9af1127",
               "megaeth": "0x68fe7f83ba331e32d9fa3def98a5538176635339", "monad": "0x9648db94f1e6b19e7d755585542981f97dc806c6",
               "plasma": "0xa29420057f3e3b9512d4786df135da1674bd74d4", "sei": "0xd84a49df125f6744018518117fe59a86d39eae75"},
    "avUSDx": {"eth": "0xf424a63e4ac41b1fac5074ccc24c7e5048fca25d", "linea": "0xc37d32b09b0bb0aa9b2a70372d7bc1216cb7d903"},
    "avBTC": {"eth": "0x84d797c33708e5bdbfdb73481530dcf8c03ec17e", "linea": "0x2d4c0d9742cd0f11b3627f103a3ddd9c8ae341b6"},
    "savBTC": {"bnb": "0x19452d507b2738adb8942cd2b0d52bb519f1790a", "eth": "0x92181c6f0fed1f1a30c0ec131f41577f81924bf5", "linea": "0x45cf31af4d67899674b50ab14093b55006fff563"},
    "avBTCx": {"eth": "0x9bc15d6dcb23efbdcc235bf54159b6e8bad23dca", "linea": "0x788002eba02a9301008f03bf59c4b233e2272eb7"},
    "avETH": {"avax": "0x223767286be11d09ae778ff608687fe858d3a2b4", "linea": "0x3449a9155afc1bab56a572fdfe22a3a2b803aac4"},
    "savETH": {"avax": "0x260c0c715a279f239cf44e2f73e964ab550738f3", "linea": "0xa0fbf835fd24bd1aafd39a0d4b1779b5b8329770", "arb": "0x23e3df1196b3249c9b0a9476f990f105591872de"},
    "avETHx": {"avax": "0xda63630094aa23b7a49368b713d68dd98f547f98", "linea": "0x01c9abfebcdcb53e72bf017fc1d17f9db38f722a"},
    "savkBTC": {"arb": "0x8d95c8bdffb02627235c51d7992b4293a8b18aab"},
}
BRIDGE_START = "2026-07-01"                                   # daily per-chain distribution is kept from this day
BRIDGE_FIRST = {"sei": "2026-11-20"}                          # Sei nodes drop old state, so its own supply is read from this day

MORPHO = "0xbbbbbbbbbb9cc5e90e3b3af64bdaf62c37eeffcb"          # Morpho Blue on Ethereum and Base
AAVE_POOLS = {                                                # Aave V3 pools, from the Aave address book API
    "eth": [["Aave", "0x87870bca3f3fd6335c3f4ce8392d69350b4fa4e2"], ["Aave", "0xae05cd22df81871bc7cc2a04becfb516bfe332c8"],
            ["Aave", "0x4e033931ad43597d96d6bcc25c280717730b58b1"], ["Aave", "0x0aa97c284e98396202b6a04024f5e2c65026f3c0"],
            ["Spark", "0xc13e21b648a5ee794902342038ff3adab66be987"]],
    "avax": [["Aave", "0x794a61358d6845594f94dc1db02a252b5b4814ad"]], "ink": [["Aave", "0x2816cf15f6d2a220e789aa011d5ee4eb6c47feba"]],
    "monad": [["Aave", "0x69a5f9ad4f96ebf0a0c792dd42a01cc5c0102fef"]], "plasma": [["Aave", "0x925a2a7214ed92428b5b1b090f80b25700095e12"]],
    "base": [["Aave", "0xa238dd80c259a72e81d7e4664a9801593f98d1c5"]],
}
PHARAOH_POOL = "0x76100cb39062993e44f66b3f777f05b5d18f801a"        # Pharaoh savUSD/avUSD pool on Avalanche
PHARAOH_NFT = ("0x0b4478e810d48b5882d4019d435a2f864bab4f39", 496432)   # position minted to a published junior wallet on 2026-08-18
CURVE_POOL = "0xf76329c6dc10fdfbee6ca520d0bf4d474e95e46e"          # Curve frxUSD (coin 0) / avUSD (coin 1) on Ethereum
SELL_SIZES = [1, 10, 50]                                      # thousand avUSD
WALLET_START = "2026-10-01"                                   # daily readings of the strategy wallets are kept from this day
POOL_START = "2026-01-23"                                     # the pool was created on 2026-01-22
AAVE_V4 = {"eth": ["0x94e7a5dcbe816e498b89ab752661904e2f56c485", "0x9ebf0c19bf7dfe859820cc09e846114b53814e52", "0x58131e79531cab1d52301228d1f7b842f26b9649",
                    "0xba1b3d55d249692b669a164024a838309b7508af", "0xe1900480ac69f0b296841cd01cc37546d92f35cd", "0xbf10bdfe177de0336afd7fccf80a904e15386219",
                    "0x973a023a77420ba610f06b3858ad991df6d85a08", "0xa37e7cdc557f3c7f745fb3f337b6439979662c46"],   # Aave V4 spokes
           "avax": ["0x435272ceff93a1e657e8abfdf0a13e95900a3a56", "0xaf22446124e566e54845f65b722e4dcbf12b650a", "0x6a37776b5e026dbdf043b4f933c323c84dd1b514", "0x3b517594277c67307cf2d7cbe6fe1d4399b68c41"]}
HOLDER_TOKENS = ["avUSD", "savUSD", "avUSDx", "avBTC", "savBTC", "avBTCx", "avETH", "savETH", "avETHx", "avkBTC", "savkBTC", "avkBTCx"]


def token(name):
    """(family, role, chain, address) of a native token."""
    for f, c in FAMS.items():
        if name in c["names"]:
            role = ("base", "senior", "junior")[c["names"].index(name)]
            return f, role, c["chain"], c[role]
    raise KeyError(name)
