import Purchases from 'react-native-purchases';
export function PaywallScreen() {
  const buy = async (pkg) => { await Purchases.purchasePackage(pkg); };
  return <Paywall title="TrailMix Pro" cta="Continue" onBuy={buy} />;
}
