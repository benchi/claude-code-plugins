import { Chat, Channel, MessageList, MessageInput } from 'stream-chat-react-native';
export function GroupChat({ client, channel }) {
  return (<Chat client={client}><Channel channel={channel}><MessageList /><MessageInput /></Channel></Chat>);
}
