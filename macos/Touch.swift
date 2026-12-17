import Foundation
import CryptoKit
import LocalAuthentication
import Security

// Store only the wrapped Secure Enclave key and the authenticated ciphertext.
struct Envelope: Codable {
    let wrapped: Data
    let peer: Data
    let box: Data
}
enum Failure: Error { case unavailable, invalid }
typealias HardwareKey = SecureEnclave.P256.KeyAgreement.PrivateKey
func derive(_ shared: SharedSecret, _ purpose: Data) -> SymmetricKey {
    shared.hkdfDerivedSymmetricKey(using: SHA256.self, salt: Data("Fluxo Mac v1".utf8),
                                  sharedInfo: purpose, outputByteCount: 32)
}

func run() throws {
    let context = LAContext()
    guard SecureEnclave.isAvailable,
          context.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: nil),
          context.biometryType == .touchID else { throw Failure.unavailable }
    let args = CommandLine.arguments
    if args.count == 2 && args[1] == "available" { return }
    guard args.count == 3, args[2].range(of: #"^(R1-Signatur|Server-Signatur|APK-Signatur|fluxo-[0-9]{4}-[a-f0-9]{64})$"#, options: .regularExpression) != nil,
          isatty(STDIN_FILENO) == 0, isatty(STDOUT_FILENO) == 0 else { throw Failure.invalid }
    let purpose = Data(args[2].utf8)
    let input = FileHandle.standardInput.readDataToEndOfFile()
    let output: Data
    switch args[1] {
    case "seal":
        guard !input.isEmpty, input.count <= 1024,
              let access = SecAccessControlCreateWithFlags(nil, kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
                  [.privateKeyUsage, .biometryCurrentSet], nil) else { throw Failure.invalid }
        let hardware = try HardwareKey(accessControl: access, authenticationContext: context)
        let ephemeral = P256.KeyAgreement.PrivateKey()
        let key = derive(try ephemeral.sharedSecretFromKeyAgreement(with: hardware.publicKey), purpose)
        let box = try AES.GCM.seal(input, using: key, authenticating: purpose)
        guard let combined = box.combined else { throw Failure.invalid }
        output = try JSONEncoder().encode(Envelope(wrapped: hardware.dataRepresentation,
            peer: ephemeral.publicKey.x963Representation, box: combined))
    case "open":
        guard input.count <= 16384 else { throw Failure.invalid }
        context.localizedReason = "fluxo · " + (args[2] == "R1-Signatur" ? "PLAYER-Signatur" : args[2] == "Server-Signatur" ? "SERVER-Signatur" : String(args[2].prefix(21))) + " freigeben"
        context.localizedFallbackTitle = ""
        let item = try JSONDecoder().decode(Envelope.self, from: input)
        let hardware = try HardwareKey(dataRepresentation: item.wrapped, authenticationContext: context)
        let peer = try P256.KeyAgreement.PublicKey(x963Representation: item.peer)
        let key = derive(try hardware.sharedSecretFromKeyAgreement(with: peer), purpose)
        output = try AES.GCM.open(AES.GCM.SealedBox(combined: item.box), using: key, authenticating: purpose)
    default: throw Failure.invalid
    }
    FileHandle.standardOutput.write(output)
}
do { try run() } catch { exit(1) }
