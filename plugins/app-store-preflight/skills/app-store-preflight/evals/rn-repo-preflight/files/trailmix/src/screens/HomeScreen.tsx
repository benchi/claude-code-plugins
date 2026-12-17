import { Platform, Linking } from 'react-native';
const API_BASE = 'https://api.staging.trailmix.app/v2';
export function HomeScreen() {
  const isAndroid = Platform.OS === 'android';
  return (<View>
    <Text>Offline maps - coming soon</Text>
    <Button title="Get it on Google Play" onPress={() => Linking.openURL('https://play.google.com/store/apps/details?id=com.trailmix.app')} />
  </View>);
}
