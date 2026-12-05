// The addresses the minter derives: the Jetton wallet of an owner (the reference's) and the claim record of a key.
import "storage"

fun calcDeployedJettonWallet(ownerAddress: address, minterAddress: address, jettonWalletCode: cell): AutoDeployAddress {
    val emptyWalletStorage: WalletStorage = {
        jettonBalance: 0,
        ownerAddress,
        minterAddress,
    };

    return {
        stateInit: {
            code: jettonWalletCode,
            data: emptyWalletStorage.toCell()
        }
    }
}

fun calcAddressOfJettonWallet(ownerAddress: address, minterAddress: address, jettonWalletCode: cell) {
    val jwDeployed = calcDeployedJettonWallet(ownerAddress, minterAddress, jettonWalletCode);
    return jwDeployed.calculateAddress()
}

fun calcDeployedRecord(key: uint256, minterAddress: address, recordCode: cell): AutoDeployAddress {
    val emptyRecordStorage: RecordStorage = {
        minterAddress,
        key,
        claimed: 0,
    };

    return {
        stateInit: {
            code: recordCode,
            data: emptyRecordStorage.toCell()
        }
    }
}

fun calcAddressOfRecord(key: uint256, minterAddress: address, recordCode: cell) {
    return calcDeployedRecord(key, minterAddress, recordCode).calculateAddress()
}
