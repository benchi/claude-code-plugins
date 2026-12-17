import auth from '@react-native-firebase/auth';
import { GoogleSignin } from '@react-native-google-signin/google-signin';
export async function signUp(email, password) {
  return auth().createUserWithEmailAndPassword(email, password);
}
export async function signInWithGoogle() { await GoogleSignin.signIn(); }
